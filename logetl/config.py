"""Configuration loading (config/logetl.toml + environment overrides)."""
from __future__ import annotations

import getpass
import os
from dataclasses import dataclass, field
from pathlib import Path

try:
    import tomllib
except ModuleNotFoundError:  # Python < 3.11 (Ubuntu 22.04 ships 3.10)
    import tomli as tomllib

PROJECT_ROOT = Path(os.environ.get("LOGETL_HOME", Path(__file__).resolve().parent.parent))
DEFAULT_CONFIG = PROJECT_ROOT / "config" / "logetl.toml"


@dataclass
class Config:
    input_files: list[Path]
    default_batch_size: int = 500_000
    snapshot_every: int = 0
    keep_latest_staging: bool = True
    malformed_sample_limit: int = 1000
    pg_dsn: str = "host=127.0.0.1 port=5432 dbname=logetl user=logetl password=logetl"
    mongo_uri: str = "mongodb://127.0.0.1:27017"
    mongo_db: str = "logetl"
    webhdfs: str = "http://127.0.0.1:9870"
    hdfs_base: str = "/logetl"
    hdfs_user: str = field(default_factory=getpass.getuser)
    project_root: Path = PROJECT_ROOT

    @property
    def pipelines_dir(self) -> Path:
        return self.project_root / "pipelines"

    @property
    def runs_log_dir(self) -> Path:
        d = self.project_root / "results" / "run_logs"
        d.mkdir(parents=True, exist_ok=True)
        return d


def load_config(path: str | os.PathLike | None = None) -> Config:
    cfg_path = Path(path) if path else DEFAULT_CONFIG
    with open(cfg_path, "rb") as fh:
        raw = tomllib.load(fh)
    files = [Path(p) if Path(p).is_absolute() else PROJECT_ROOT / p for p in raw["input"]["files"]]
    run = raw.get("run", {})
    pg = raw.get("postgres", {})
    mg = raw.get("mongodb", {})
    hd = raw.get("hdfs", {})
    return Config(
        input_files=files,
        default_batch_size=int(run.get("default_batch_size", 500_000)),
        snapshot_every=int(run.get("snapshot_every", 0)),
        keep_latest_staging=bool(run.get("keep_latest_staging", True)),
        malformed_sample_limit=int(run.get("malformed_sample_limit", 1000)),
        pg_dsn=os.environ.get("LOGETL_PG_DSN", pg.get("dsn", Config.pg_dsn)),
        mongo_uri=os.environ.get("LOGETL_MONGO_URI", mg.get("uri", Config.mongo_uri)),
        mongo_db=mg.get("database", "logetl"),
        webhdfs=os.environ.get("LOGETL_WEBHDFS", hd.get("webhdfs", Config.webhdfs)),
        hdfs_base=hd.get("base_dir", "/logetl"),
    )
