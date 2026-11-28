"""MongoDB pipeline (aggregation-framework pipelines, see pipelines/mongodb).

Division of work:
  * the driver only performs EXTRACT: the raw lines of a batch are bulk-inserted
    unchanged into a staging collection (one ``insert_many`` per batch);
  * parsing, cleaning, transformation, malformed-record detection and all three
    queries run INSIDE mongod as aggregation pipelines ($regexFind, $group, ...).
"""
from __future__ import annotations

import copy
import json
import re

from pymongo import ASCENDING, MongoClient
from pymongo.errors import PyMongoError

from logetl.batcher import Batch
from logetl.engines.base import BatchOutcome, Engine, EngineNotReady, RunContext

FILES = {"ETL": "etl_parse_batch.json", "Q1": "q1_daily_traffic.json",
         "Q2": "q2_top_resources.json", "Q3": "q3_hourly_errors.json"}
COLUMNS = {
    "Q1": ("log_date", "status_code", "request_count", "total_bytes"),
    "Q2": ("resource_path", "request_count", "total_bytes", "distinct_host_count"),
    "Q3": ("log_date", "log_hour", "error_request_count", "total_request_count", "error_rate",
           "distinct_error_hosts"),
}
_RUN_COLL = re.compile(r"^r\d{5}_(stage|parsed)$")


def _substitute(node, values: dict):
    """Replace placeholder strings (e.g. "__MATCH__") anywhere in a pipeline."""
    if isinstance(node, str) and node in values:
        return copy.deepcopy(values[node])
    if isinstance(node, list):
        return [_substitute(x, values) for x in node]
    if isinstance(node, dict):
        return {k: _substitute(v, values) for k, v in node.items()}
    return node


class MongoEngine(Engine):
    name = "mongodb"

    def __init__(self, cfg, log):
        super().__init__(cfg, log)
        self.client = MongoClient(cfg.mongo_uri, serverSelectionTimeoutMS=5000)
        self.db = self.client[cfg.mongo_db]
        self.pipelines = {k: json.loads((cfg.pipelines_dir / "mongodb" / f).read_text(encoding="utf-8"))["pipeline"]
                          for k, f in FILES.items()}

    def describe(self) -> str:
        try:
            v = self.client.server_info()["version"]
        except PyMongoError:
            v = "?"
        return f"MongoDB {v} (aggregation framework, WiredTiger)"

    def check_ready(self) -> None:
        try:
            self.client.admin.command("ping")
        except PyMongoError as e:
            raise EngineNotReady(f"MongoDB not reachable ({e}) - run:  bash setup/start_services.sh mongodb") from e

    def _stage(self, run):
        return self.db[f"{run.tag}_stage"]

    def _parsed(self, run):
        return self.db[f"{run.tag}_parsed"]

    def prepare(self, run: RunContext) -> None:
        for name in self.db.list_collection_names():
            if _RUN_COLL.match(name):
                self.log.detail(f"dropping previous staging collection {name}")
                self.db.drop_collection(name)
        parsed = self._parsed(run)
        self.db.create_collection(parsed.name)
        parsed.create_index([("batch_id", ASCENDING), ("is_valid", ASCENDING)], name="batch_valid")

    def process_batch(self, run: RunContext, batch: Batch) -> BatchOutcome:
        stage, parsed = self._stage(run), self._parsed(run)
        # EXTRACT: raw lines, unchanged, one bulk insert for the whole batch
        docs = [{"_id": batch.first_line_no + i, "batch_id": batch.batch_id, "raw": line}
                for i, line in enumerate(batch.decoded())]
        stage.insert_many(docs, ordered=False)
        del docs
        # TRANSFORM inside mongod: parse/clean/derive -> merge into the parsed collection
        etl = _substitute(self.pipelines["ETL"], {"__PARSED_COLL__": parsed.name})
        stage.aggregate(etl, allowDiskUse=True)
        stage.drop()
        total = parsed.count_documents({"batch_id": batch.batch_id})
        valid = parsed.count_documents({"batch_id": batch.batch_id, "is_valid": True})
        sample = []
        if total - valid:
            sample = [d["raw"] for d in parsed.find({"batch_id": batch.batch_id, "is_valid": False},
                                                     {"raw": 1}).limit(run.malformed_limit)]
        return BatchOutcome(total=total, valid=valid, malformed=total - valid, malformed_sample=sample)

    def run_query(self, run: RunContext, query_id: str, watermark: int) -> list:
        match = {"is_valid": True}
        if watermark < run.last_batch_id:
            match["batch_id"] = {"$lte": watermark}
        pipeline = _substitute(self.pipelines[query_id], {"__MATCH__": match})
        cols = COLUMNS[query_id]
        return [tuple(doc[c] for c in cols) for doc in self._parsed(run).aggregate(pipeline, allowDiskUse=True)]

    def finalize(self, run: RunContext, success: bool) -> None:
        try:
            self._stage(run).drop()
        except PyMongoError:
            pass

    def close(self) -> None:
        self.client.close()
