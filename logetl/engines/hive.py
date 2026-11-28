"""Apache Hive pipeline (HiveQL scripts, see pipelines/hive), MapReduce engine on YARN."""
from __future__ import annotations

import os
import posixpath
import subprocess
from pathlib import Path

from logetl.batcher import Batch
from logetl.engines.base import BatchOutcome, RunContext
from logetl.engines.hadoop_common import HadoopEngine
from logetl.results import split_tsv

SCRIPTS = {"Q1": "q1_daily_traffic.hql", "Q2": "q2_top_resources.hql", "Q3": "q3_hourly_errors.hql"}
NCOLS = {"Q1": 4, "Q2": 4, "Q3": 6}


class HiveEngine(HadoopEngine):
    name = "hive"
    required_binaries = ("hadoop", "hive")

    @property
    def scripts(self):
        return self.cfg.pipelines_dir / "hive"

    @property
    def workdir(self) -> str:
        d = Path(os.environ.get("STACK_DATA", Path.home() / "bigdata" / "data")) / "hive"
        d.mkdir(parents=True, exist_ok=True)
        return str(d)

    def describe(self) -> str:
        try:
            out = subprocess.run(["hive", "--version"], capture_output=True, text=True, timeout=120).stdout
            hv = next((ln for ln in out.splitlines() if ln.startswith("Hive ")), "Hive").strip()
        except Exception:
            hv = "Hive"
        return f"Apache {hv} (execution engine: mr, metastore: Derby) - {self.version_string()}"

    def _hive(self, script: str, **hivevars) -> str:
        cmd = ["hive", "-S", "--hiveconf", "hive.root.logger=WARN,console"]
        for k, v in hivevars.items():
            cmd += ["--hivevar", f"{k}={v}"]
        cmd += ["-f", str(self.scripts / script)]
        return self.run(cmd, cwd=self.workdir)

    def prepare(self, run: RunContext) -> None:
        super().prepare(run)                         # wipes /logetl/hive (previous staging)
        raw_root = posixpath.join(self.run_root(run), "raw")
        self.hdfs.mkdirs(raw_root)
        self._hive("00_create_tables.hql", RAW_ROOT=raw_root)

    def process_batch(self, run: RunContext, batch: Batch) -> BatchOutcome:
        raw = self.stage_raw(run, batch)
        out = self._hive("etl_batch.hql", RUN_TAG=run.tag, BATCH_ID=batch.batch_id, RAW_DIR=raw,
                         MALFORMED_LIMIT=run.malformed_limit)
        stats, sample = None, []
        for line in out.splitlines():
            if line.startswith("LOGETL_STATS\t"):
                stats = [int(x) for x in line.split("\t")[1:4]]
            elif line.startswith("LOGETL_MALFORMED\t"):
                sample.append(line.split("\t", 1)[1])
        if stats is None:
            raise RuntimeError("Hive did not report batch statistics (LOGETL_STATS)")
        total, valid, malformed = stats
        return BatchOutcome(total=total, valid=valid, malformed=malformed, malformed_sample=sample)

    def run_query(self, run: RunContext, query_id: str, watermark: int) -> list:
        out = self.out_dir(run, watermark, query_id)
        self._hive(SCRIPTS[query_id], RUN_TAG=run.tag, MAX_BATCH=watermark, OUT_DIR=out)
        return split_tsv(self.read_output(out), NCOLS[query_id])
