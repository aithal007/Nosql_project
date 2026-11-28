"""Execution-technology registry."""
from __future__ import annotations

from logetl.engines.base import Engine, EngineNotReady  # noqa: F401


def get_engine(name: str, cfg, log) -> Engine:
    if name == "pig":
        from logetl.engines.pig import PigEngine
        return PigEngine(cfg, log)
    if name == "mapreduce":
        from logetl.engines.mapreduce import MapReduceEngine
        return MapReduceEngine(cfg, log)
    if name == "hive":
        from logetl.engines.hive import HiveEngine
        return HiveEngine(cfg, log)
    if name == "mongodb":
        from logetl.engines.mongodb import MongoEngine
        return MongoEngine(cfg, log)
    raise ValueError(f"unknown pipeline '{name}' (choose pig, mapreduce, mongodb or hive)")
