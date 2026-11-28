"""Apache Pig pipeline (Pig Latin scripts, see pipelines/pig), MapReduce mode on YARN."""
from __future__ import annotations

import posixpath
import subprocess

from logetl.batcher import Batch
from logetl.engines.base import BatchOutcome, RunContext
from logetl.engines.hadoop_common import HadoopEngine
from logetl.results import split_tsv

SCRIPTS = {"Q1": "q1_daily_traffic.pig", "Q2": "q2_top_resources.pig", "Q3": "q3_hourly_errors.pig"}
NCOLS = {"Q1": 4, "Q2": 4, "Q3": 6}


class PigEngine(HadoopEngine):
    name = "pig"
    required_binaries = ("hadoop", "pig")

    @property
    def scripts(self):
        return self.cfg.pipelines_dir / "pig"

    def describe(self) -> str:
        try:
            pv = subprocess.run(["pig", "-version"], capture_output=True, text=True, timeout=120).stdout
            pv = next((ln for ln in pv.splitlines() if "Apache Pig" in ln), "Apache Pig").strip()
        except Exception:
            pv = "Apache Pig"
        return f"{pv} (mapreduce mode) - {self.version_string()}"

    def _pig(self, script: str, **params) -> str:
        cmd = ["pig", "-x", "mapreduce", "-l", str(self.cfg.runs_log_dir)]
        for k, v in params.items():
            cmd += ["-param", f"{k}={v}"]
        cmd += ["-f", str(self.scripts / script)]
        return self.run(cmd, cwd=str(self.cfg.runs_log_dir))

    def process_batch(self, run: RunContext, batch: Batch) -> BatchOutcome:
        raw = self.stage_raw(run, batch)
        out = self.batch_dir(run, batch.batch_id)
        self._pig("etl_batch.pig", INPUT=raw, OUTPUT=out, BATCH_ID=batch.batch_id)
        stats = split_tsv(self.read_output(posixpath.join(out, "stats")), 3)
        if len(stats) != 1 or int(stats[0][0]) != batch.batch_id:
            raise RuntimeError(f"Pig batch statistics missing/invalid: {stats}")
        total, valid = int(stats[0][1]), int(stats[0][2])
        sample = []
        if total - valid:
            sample = self.read_malformed(posixpath.join(out, "malformed"), run.malformed_limit)
        return BatchOutcome(total=total, valid=valid, malformed=total - valid, malformed_sample=sample)

    def run_query(self, run: RunContext, query_id: str, watermark: int) -> list:
        inputs = ",".join(posixpath.join(self.batch_dir(run, b), "parsed")
                          for b in self.parsed_batches(run, watermark))
        if not inputs:
            return []
        out = self.out_dir(run, watermark, query_id)
        if self.hdfs.exists(out):
            self.hdfs.delete(out)
        self._pig(SCRIPTS[query_id], PARSED=inputs, OUTPUT=out)
        return split_tsv(self.read_output(out), NCOLS[query_id])
