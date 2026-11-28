"""Hadoop MapReduce pipeline (hand-written Java jobs, see pipelines/mapreduce)."""
from __future__ import annotations

import json
import posixpath

from logetl.batcher import Batch
from logetl.engines.base import BatchOutcome, EngineNotReady, RunContext
from logetl.engines.hadoop_common import HadoopEngine, parse_result_line
from logetl.results import split_tsv
from logetl.shell import run_command

DRIVER = "edu.das839.logetl.mr.LogEtlDriver"
NCOLS = {"Q1": 4, "Q2": 4, "Q3": 6}


class MapReduceEngine(HadoopEngine):
    name = "mapreduce"

    @property
    def project_dir(self):
        return self.cfg.pipelines_dir / "mapreduce"

    @property
    def jar(self):
        return self.project_dir / "target" / "logetl-mr.jar"

    def describe(self) -> str:
        return f"{self.version_string()} - Java MapReduce jobs ({self.jar.name})"

    def _needs_build(self) -> bool:
        if not self.jar.exists():
            return True
        newest = max(p.stat().st_mtime for p in (self.project_dir / "src").rglob("*.java"))
        return newest > self.jar.stat().st_mtime

    def prepare(self, run: RunContext) -> None:
        if self._needs_build():
            self.log.info("building MapReduce jar (javac) ...")
            run_command(["bash", str(self.project_dir / "build.sh")], self.log)
        if not self.jar.exists():
            raise EngineNotReady("MapReduce jar missing - run: bash pipelines/mapreduce/build.sh")
        super().prepare(run)

    def _hadoop_jar(self, *args: str) -> dict:
        out = self.run(["hadoop", "jar", str(self.jar), DRIVER, *args])
        return json.loads(parse_result_line(out))

    def process_batch(self, run: RunContext, batch: Batch) -> BatchOutcome:
        raw = self.stage_raw(run, batch)
        out = self.batch_dir(run, batch.batch_id)
        res = self._hadoop_jar("parse", raw, out, str(batch.batch_id))
        sample = []
        if res["malformed"]:
            sample = self.read_malformed(posixpath.join(out, "malformed"), run.malformed_limit)
        return BatchOutcome(total=res["total"], valid=res["valid"], malformed=res["malformed"],
                            malformed_sample=sample)

    def run_query(self, run: RunContext, query_id: str, watermark: int) -> list:
        inputs = ",".join(posixpath.join(self.batch_dir(run, b), "parsed")
                          for b in self.parsed_batches(run, watermark))
        if not inputs:
            return []
        out = self.out_dir(run, watermark, query_id)
        if query_id == "Q2":
            self._hadoop_jar("q2", out, out + "_stage1", inputs)
        else:
            self._hadoop_jar(query_id.lower(), out, inputs)
        return split_tsv(self.read_output(out), NCOLS[query_id])
