"""PostgreSQL access: run/batch metadata, result loading and report queries."""
from __future__ import annotations

import hashlib
import os
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Iterable

import psycopg
from psycopg.rows import dict_row

from logetl import spec
from logetl.config import PROJECT_ROOT
from logetl.results import QueryOutput

SCHEMA_FILE = PROJECT_ROOT / "sql" / "schema.sql"


@dataclass
class BatchRecord:
    batch_id: int
    batch_size: int
    valid_records: int
    malformed_records: int
    first_line_no: int
    last_line_no: int
    started_at: datetime
    finished_at: datetime
    duration_seconds: float


class Store:
    def __init__(self, dsn: str):
        self.dsn = dsn
        self.conn = psycopg.connect(dsn, autocommit=False)
        tz = os.environ.get("TZ")
        if tz:                      # timestamps come back in the user's time zone (setup/env.sh sets TZ)
            try:
                with self.conn.cursor() as cur:
                    cur.execute("SELECT set_config('TimeZone', %s, false)", (tz,))
                self.conn.commit()
            except psycopg.Error:
                self.conn.rollback()

    def close(self) -> None:
        self.conn.close()

    # ------------------------------------------------------------ run lock
    RUN_LOCK_KEY = 8392026          # one LogETL run at a time (staging areas are shared)

    def try_run_lock(self) -> bool:
        """Session-level advisory lock, released automatically when the connection closes."""
        with self.conn.cursor() as cur:
            cur.execute("SELECT pg_try_advisory_lock(%s)", (self.RUN_LOCK_KEY,))
            ok = bool(cur.fetchone()[0])
        self.conn.commit()
        return ok

    # ------------------------------------------------------------ schema
    def ensure_schema(self, schema_file: Path = SCHEMA_FILE) -> None:
        """Apply sql/schema.sql (idempotent) once per distinct version of the file."""
        sql = schema_file.read_text(encoding="utf-8")
        digest = hashlib.sha256(sql.encode("utf-8")).hexdigest()
        with self.conn.cursor() as cur:
            cur.execute("CREATE TABLE IF NOT EXISTS logetl_schema_version "
                        "(sha256 TEXT PRIMARY KEY, applied_at TIMESTAMPTZ NOT NULL DEFAULT now())")
            cur.execute("SELECT 1 FROM logetl_schema_version WHERE sha256 = %s", (digest,))
            if cur.fetchone() is None:
                cur.execute(sql)
                cur.execute("INSERT INTO logetl_schema_version (sha256) VALUES (%s)", (digest,))
        self.conn.commit()

    # -------------------------------------------------------------- runs
    def create_run(self, pipeline: str, batch_size: int, snapshot_every: int, input_files: str,
                   engine_info: str, host_info: str, label: str = "manual") -> int:
        with self.conn.cursor() as cur:
            cur.execute(
                """INSERT INTO etl_run (pipeline, batch_size, snapshot_every, input_files, engine_info, host_info, label)
                   VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING run_id""",
                (pipeline, batch_size, snapshot_every, input_files, engine_info, host_info, label))
            run_id = cur.fetchone()[0]
        self.conn.commit()
        return run_id

    def record_batch(self, run_id: int, pipeline: str, b: BatchRecord) -> None:
        with self.conn.cursor() as cur:
            cur.execute(
                """INSERT INTO etl_batch (run_id, batch_id, pipeline, batch_size, valid_records, malformed_records,
                                          first_line_no, last_line_no, started_at, finished_at, duration_seconds)
                   VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                (run_id, b.batch_id, pipeline, b.batch_size, b.valid_records, b.malformed_records,
                 b.first_line_no, b.last_line_no, b.started_at, b.finished_at, b.duration_seconds))
        self.conn.commit()

    def store_malformed(self, run_id: int, pipeline: str, batch_id: int, lines: Iterable[str]) -> None:
        rows = [(run_id, pipeline, batch_id, ln.replace("\x00", "")) for ln in lines]
        if not rows:
            return
        with self.conn.cursor() as cur:
            cur.executemany("INSERT INTO malformed_record (run_id, pipeline, batch_id, raw_line) VALUES (%s,%s,%s,%s)",
                            rows)
        self.conn.commit()

    def store_results(self, run_id: int, pipeline: str, watermark: int, outputs: dict[str, QueryOutput]) -> None:
        """Write one result snapshot (all three queries) in ONE transaction."""
        with self.conn.cursor() as cur:
            for qid, out in outputs.items():
                cur.execute(
                    """INSERT INTO query_execution (run_id, query_id, batch_id, pipeline, query_name, started_at,
                                                    finished_at, duration_seconds, result_rows)
                       VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                    (run_id, qid, watermark, pipeline, out.name, out.started_at, out.finished_at,
                     out.duration_seconds, len(out.rows)))
                ts = out.finished_at
                if qid == "Q1":
                    cur.executemany(
                        """INSERT INTO q1_daily_traffic (run_id, pipeline, batch_id, executed_at, log_date,
                                                         status_code, request_count, total_bytes)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s)""",
                        [(run_id, pipeline, watermark, ts, *r) for r in out.rows])
                elif qid == "Q2":
                    cur.executemany(
                        """INSERT INTO q2_top_resources (run_id, pipeline, batch_id, executed_at, rank, resource_path,
                                                         request_count, total_bytes, distinct_host_count)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        [(run_id, pipeline, watermark, ts, i, *r) for i, r in enumerate(out.rows, 1)])
                elif qid == "Q3":
                    cur.executemany(
                        """INSERT INTO q3_hourly_errors (run_id, pipeline, batch_id, executed_at, log_date, log_hour,
                                                         error_request_count, total_request_count, error_rate,
                                                         distinct_error_hosts)
                           VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)""",
                        [(run_id, pipeline, watermark, ts, *r) for r in out.rows])
        self.conn.commit()

    def finish_run(self, run_id: int, started_at: datetime, finished_at: datetime, runtime: float,
                   total: int, valid: int, malformed: int, num_batches: int) -> None:
        avg = round(total / num_batches, 2) if num_batches else None
        with self.conn.cursor() as cur:
            cur.execute(
                """UPDATE etl_run SET status='SUCCESS', started_at=%s, finished_at=%s, runtime_seconds=%s,
                          total_records=%s, valid_records=%s, malformed_records=%s, num_batches=%s,
                          avg_batch_size=%s
                   WHERE run_id=%s""",
                (started_at, finished_at, runtime, total, valid, malformed, num_batches, avg, run_id))
        self.conn.commit()

    def fail_run(self, run_id: int, error: str) -> None:
        try:
            self.conn.rollback()
            with self.conn.cursor() as cur:
                cur.execute("UPDATE etl_run SET status='FAILED', error_message=%s WHERE run_id=%s",
                            (error[:4000], run_id))
            self.conn.commit()
        except Exception:  # pragma: no cover - best effort
            pass

    # ------------------------------------------------------------ reads
    def _all(self, sql: str, params=()) -> list[dict]:
        with self.conn.cursor(row_factory=dict_row) as cur:
            cur.execute(sql, params)
            rows = cur.fetchall()
        self.conn.commit()
        return rows

    def get_run(self, run_id: int) -> dict | None:
        rows = self._all("SELECT * FROM etl_run WHERE run_id=%s", (run_id,))
        return rows[0] if rows else None

    def latest_run_id(self, pipeline: str | None = None, status: str = "SUCCESS") -> int | None:
        if pipeline:
            rows = self._all("""SELECT max(run_id) AS m FROM etl_run
                                WHERE status=%s AND pipeline=%s AND label <> 'selftest'""", (status, pipeline))
        else:
            rows = self._all("SELECT max(run_id) AS m FROM etl_run WHERE status=%s AND label <> 'selftest'",
                             (status,))
        return rows[0]["m"] if rows else None

    def list_runs(self, limit: int = 50) -> list[dict]:
        return self._all("SELECT * FROM v_run_overview ORDER BY run_id DESC LIMIT %s", (limit,))

    def get_batches(self, run_id: int) -> list[dict]:
        return self._all("SELECT * FROM etl_batch WHERE run_id=%s ORDER BY batch_id", (run_id,))

    def get_query_execs(self, run_id: int) -> list[dict]:
        return self._all("SELECT * FROM query_execution WHERE run_id=%s ORDER BY batch_id, query_id", (run_id,))

    def get_results(self, run_id: int, query_id: str, watermark: int) -> list[dict]:
        table = spec.QUERIES[query_id]["table"]
        order = {"Q1": "log_date, status_code", "Q2": "rank", "Q3": "log_date, log_hour"}[query_id]
        return self._all(f"SELECT * FROM {table} WHERE run_id=%s AND batch_id=%s ORDER BY {order}",
                         (run_id, watermark))

    def get_malformed(self, run_id: int, limit: int = 50) -> list[dict]:
        return self._all("SELECT batch_id, raw_line FROM malformed_record WHERE run_id=%s ORDER BY batch_id LIMIT %s",
                         (run_id, limit))

    @staticmethod
    def _success_filter(batch_size: int | None, label: str | None) -> tuple[str, tuple]:
        cond = ["status='SUCCESS'"]
        params: list = []
        if label:
            cond.append("label=%s")
            params.append(label)
        else:
            cond.append("label <> 'selftest'")
        if batch_size:
            cond.append("batch_size=%s")
            params.append(batch_size)
        return " AND ".join(cond), tuple(params)

    def latest_successful_by_pipeline(self, batch_size: int | None = None, label: str | None = None) -> dict[str, int]:
        where, params = self._success_filter(batch_size, label)
        rows = self._all(f"SELECT pipeline, max(run_id) AS run_id FROM etl_run WHERE {where} GROUP BY pipeline", params)
        return {r["pipeline"]: r["run_id"] for r in rows}

    def successful_batch_sizes(self, label: str | None = None) -> list[int]:
        where, params = self._success_filter(None, label)
        rows = self._all(f"SELECT DISTINCT batch_size FROM etl_run WHERE {where} ORDER BY batch_size DESC", params)
        return [r["batch_size"] for r in rows]

    def successful_runs(self, label: str | None = None) -> list[dict]:
        if label:
            return self._all("SELECT * FROM etl_run WHERE status='SUCCESS' AND label=%s ORDER BY run_id", (label,))
        return self._all("SELECT * FROM etl_run WHERE status='SUCCESS' AND label <> 'selftest' ORDER BY run_id")
