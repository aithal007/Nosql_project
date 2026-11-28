"""Shared plumbing for the three Hadoop-based pipelines (Pig, MapReduce, Hive)."""
from __future__ import annotations

import os
import posixpath
import re
import subprocess

import requests

from logetl.batcher import Batch
from logetl.engines.base import Engine, EngineNotReady, RunContext
from logetl.hdfs import WebHDFS, WebHDFSError
from logetl.shell import run_command, which


class HadoopEngine(Engine):
    yarn_rm = "http://127.0.0.1:8088"
    required_binaries: tuple[str, ...] = ("hadoop",)

    def __init__(self, cfg, log):
        super().__init__(cfg, log)
        self.hdfs = WebHDFS(cfg.webhdfs, cfg.hdfs_user)

    # ------------------------------------------------------------ layout
    def pipeline_root(self) -> str:
        return posixpath.join(self.cfg.hdfs_base, self.name)

    def run_root(self, run: RunContext) -> str:
        return posixpath.join(self.pipeline_root(), run.tag)

    def raw_dir(self, run: RunContext, batch_id: int) -> str:
        return posixpath.join(self.run_root(run), "raw", f"batch_{batch_id:05d}")

    def batch_dir(self, run: RunContext, batch_id: int) -> str:
        return posixpath.join(self.run_root(run), "etl", f"batch_{batch_id:05d}")

    def out_dir(self, run: RunContext, watermark: int, query_id: str) -> str:
        return posixpath.join(self.run_root(run), "out", f"upto_batch_{watermark:05d}", query_id.lower())

    # ------------------------------------------------------------ checks
    def check_ready(self) -> None:
        for b in self.required_binaries:
            if not which(b):
                raise EngineNotReady(f"'{b}' not found on PATH - run:  source setup/env.sh")
        if not self.hdfs.ping():
            raise EngineNotReady("HDFS (WebHDFS :9870) is not reachable - run:  bash setup/start_services.sh hadoop")
        try:
            info = requests.get(self.yarn_rm + "/ws/v1/cluster/info", timeout=5).json()["clusterInfo"]
            if info.get("state") != "STARTED":
                raise EngineNotReady("YARN ResourceManager not started")
            nodes = requests.get(self.yarn_rm + "/ws/v1/cluster/nodes", timeout=5).json()
            if not (nodes.get("nodes") or {}).get("node"):
                raise EngineNotReady("no YARN NodeManager registered - run:  bash setup/start_services.sh hadoop")
        except requests.RequestException as e:
            raise EngineNotReady(f"YARN ResourceManager (:8088) not reachable ({e}) - "
                                 "run:  bash setup/start_services.sh hadoop") from e

    def version_string(self) -> str:
        try:
            out = subprocess.run(["hadoop", "version"], capture_output=True, text=True, timeout=60).stdout
            hv = out.splitlines()[0].strip() if out else "Hadoop ?"
        except Exception:
            hv = "Hadoop ?"
        jv = os.environ.get("JAVA_HOME", "").rstrip("/").split("/")[-1]
        return f"{hv} on YARN (pseudo-distributed), {jv}"

    # ------------------------------------------------------------ lifecycle
    def prepare(self, run: RunContext) -> None:
        root = self.pipeline_root()
        if self.hdfs.exists(root):
            self.log.detail(f"removing previous staging data {root}")
            self.hdfs.delete(root, recursive=True)
        self.hdfs.mkdirs(self.run_root(run))

    def stage_raw(self, run: RunContext, batch: Batch) -> str:
        """Copy the raw batch (bytes unchanged) into HDFS; returns its directory."""
        d = self.raw_dir(run, batch.batch_id)
        self.hdfs.mkdirs(d)
        self.hdfs.create(posixpath.join(d, "batch.log"), batch.to_bytes())
        return d

    def read_output(self, directory: str) -> list[str]:
        return self.hdfs.read_lines(directory)

    def read_malformed(self, directory: str, limit: int) -> list[str]:
        try:
            if not self.hdfs.exists(directory):
                return []
            return self.hdfs.read_lines(directory, keep_empty=True)[:limit]
        except WebHDFSError:
            return []

    def run(self, cmd: list[str], cwd: str | None = None) -> str:
        return run_command(cmd, self.log, cwd=cwd)


_RESULT = re.compile(r"^LOGETL_RESULT (\{.*\})\s*$", re.M)


def parse_result_line(stdout: str) -> str:
    m = _RESULT.search(stdout)
    if not m:
        raise RuntimeError("engine did not report a LOGETL_RESULT line")
    return m.group(1)
