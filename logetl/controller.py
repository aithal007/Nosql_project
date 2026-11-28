"""Run orchestration: one complete ETL run with the selected pipeline.

Timeline of a run
-----------------
  1. checks + engine.prepare()  (services up, previous staging removed, jar built,
     Hive DDL ...)                                              -- NOT timed
  2. t0: the batcher starts reading the input files            -- runtime starts
  3. for every batch: engine.process_batch()  -> batch metadata to PostgreSQL
  4. snapshot(s): engine.run_query(Q1..Q3, watermark) -> validated -> written to
     PostgreSQL in ONE transaction (pipeline, run_id, batch_id, executed_at)
  5. t1: the final results transaction has committed           -- runtime ends
  6. run metadata (runtime, totals, average batch size) is stored; report rendering
     is a separate step and therefore never part of the runtime.
"""
from __future__ import annotations

import os
import platform
import socket
import time
import traceback
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

from logetl import spec
from logetl.batcher import InputBatcher
from logetl.config import Config
from logetl.db import BatchRecord, Store
from logetl.engines import get_engine
from logetl.engines.base import RunContext
from logetl.results import QueryOutput, normalize
from logetl.shell import RunLog


class IntegrityError(RuntimeError):
    pass


class RunInProgress(RuntimeError):
    pass


@dataclass
class RunSummary:
    run_id: int
    pipeline: str
    batch_size: int
    num_batches: int
    total_records: int
    valid_records: int
    malformed_records: int
    avg_batch_size: float
    runtime_seconds: float


def _now() -> datetime:
    return datetime.now(timezone.utc)


def host_info() -> str:
    try:
        mem_kb = int(next(ln for ln in open("/proc/meminfo") if ln.startswith("MemTotal")).split()[1])
        mem = f"{mem_kb / 1024 / 1024:.1f} GiB RAM"
    except Exception:
        mem = "? RAM"
    cpu = "?"
    try:
        cpu = next(ln.split(":", 1)[1].strip() for ln in open("/proc/cpuinfo") if ln.startswith("model name"))
    except Exception:
        pass
    return f"{socket.gethostname()} | {platform.platform()} | {cpu} x{os.cpu_count()} | {mem}"


def execute_run(cfg: Config, pipeline: str, batch_size: int, snapshot_every: int | None = None,
                input_files: list[Path] | None = None, echo: bool = True, label: str = "manual") -> RunSummary:
    if pipeline not in spec.PIPELINES:
        raise ValueError(f"pipeline must be one of {spec.PIPELINES}")
    if batch_size < 1:
        raise ValueError("batch size must be >= 1")
    snapshot_every = cfg.snapshot_every if snapshot_every is None else snapshot_every
    files = [Path(f) for f in (input_files or cfg.input_files)]

    store = Store(cfg.pg_dsn)
    store.ensure_schema()
    if not store.try_run_lock():
        store.close()
        raise RunInProgress("another LogETL run is in progress - runs share the staging areas, "
                            "so only one run at a time is allowed")
    probe_log = RunLog(None, echo=echo)
    try:
        engine = get_engine(pipeline, cfg, probe_log)
        engine.check_ready()
        InputBatcher(files, batch_size)                   # fail fast if an input file is missing
    except BaseException:
        store.close()
        raise

    run_id = store.create_run(pipeline, batch_size, snapshot_every, ", ".join(str(f) for f in files),
                              engine.describe(), host_info(), label)
    log = RunLog(cfg.runs_log_dir / f"run_{run_id:05d}_{pipeline}.log", echo=echo)
    engine.log = log
    run = RunContext(run_id=run_id, pipeline=pipeline, batch_size=batch_size,
                     malformed_limit=cfg.malformed_sample_limit)
    log.info(f"run {run_id} ({run.tag}) | pipeline={pipeline} | batch_size={batch_size:,} | "
             f"snapshot_every={snapshot_every}")
    log.info(f"engine: {engine.describe()}")
    log.progress("run_started", run_id=run_id, pipeline=pipeline, batch_size=batch_size)

    success = False
    try:
        log.info("preparing engine (not timed) ...")
        engine.prepare(run)

        # ------------------------------------------------------------ timed section
        batcher = InputBatcher(files, batch_size)
        started_at = _now()
        t0 = time.perf_counter()
        log.info("t0: reading input files")
        total = valid = malformed = 0
        last_snapshot = 0

        def snapshot(watermark: int) -> None:
            outputs: dict[str, QueryOutput] = {}
            for qid in spec.QUERY_IDS:
                q_start, qt0 = _now(), time.perf_counter()
                raw_rows = engine.run_query(run, qid, watermark)
                rows = normalize(qid, raw_rows)
                dur = time.perf_counter() - qt0
                outputs[qid] = QueryOutput(qid, rows, q_start, _now(), dur)
                log.info(f"  {qid} {spec.QUERIES[qid]['name']:<24s} {len(rows):>5} rows  {dur:7.1f}s  "
                         f"(batches 1..{watermark})")
                log.progress("query_done", query_id=qid, watermark=watermark, rows=len(rows), seconds=round(dur, 3))
            store.store_results(run_id, pipeline, watermark, outputs)   # one transaction
            log.info(f"  results for batches 1..{watermark} committed to PostgreSQL")

        for batch in batcher:
            b_start, bt0 = _now(), time.perf_counter()
            outcome = engine.process_batch(run, batch)
            if outcome.total != batch.size or outcome.valid + outcome.malformed != batch.size:
                raise IntegrityError(
                    f"batch {batch.batch_id}: engine accounted for {outcome.valid}+{outcome.malformed}"
                    f"={outcome.valid + outcome.malformed} of {batch.size} records (total seen {outcome.total})")
            dur = time.perf_counter() - bt0
            rec = BatchRecord(batch.batch_id, batch.size, outcome.valid, outcome.malformed,
                              batch.first_line_no, batch.last_line_no, b_start, _now(), dur)
            store.record_batch(run_id, pipeline, rec)
            if outcome.malformed_sample:
                store.store_malformed(run_id, pipeline, batch.batch_id, outcome.malformed_sample)
            run.valid_by_batch[batch.batch_id] = outcome.valid
            total += batch.size
            valid += outcome.valid
            malformed += outcome.malformed
            log.info(f"batch {batch.batch_id:>4}: {batch.size:>9,} records  valid={outcome.valid:,}  "
                     f"malformed={outcome.malformed}  {dur:6.1f}s")
            log.progress("batch_done", batch_id=batch.batch_id, size=batch.size, valid=outcome.valid,
                         malformed=outcome.malformed, seconds=round(dur, 3), records_so_far=total)
            if snapshot_every and batch.batch_id % snapshot_every == 0:
                snapshot(batch.batch_id)
                last_snapshot = batch.batch_id

        num_batches = batcher.batches_emitted
        if num_batches == 0:
            raise IntegrityError("input contained no records")
        if last_snapshot != num_batches:
            log.info(f"running queries over batches 1..{num_batches} ...")
            snapshot(num_batches)
        runtime = time.perf_counter() - t0
        finished_at = _now()
        # ------------------------------------------------------------ end timed section

        store.finish_run(run_id, started_at, finished_at, runtime, total, valid, malformed, num_batches)
        avg = total / num_batches
        log.info(f"run {run_id} SUCCESS | records={total:,} valid={valid:,} malformed={malformed:,} | "
                 f"batches={num_batches} avg_batch_size={avg:,.2f} | runtime={runtime:.2f}s")
        log.progress("run_finished", run_id=run_id, status="SUCCESS", runtime=round(runtime, 3),
                     num_batches=num_batches, total=total, malformed=malformed)
        success = True
        return RunSummary(run_id, pipeline, batch_size, num_batches, total, valid, malformed, avg, runtime)
    except BaseException as e:
        store.fail_run(run_id, f"{type(e).__name__}: {e}")  # first: logging can fail if the UI closed our pipe
        log.info(f"run {run_id} FAILED: {e}")
        log.detail(traceback.format_exc())
        log.progress("run_finished", run_id=run_id, status="FAILED", error=str(e)[:500])
        raise
    finally:
        try:
            engine.finalize(run, success)
        finally:
            engine.close()
            log.close()
            store.close()                                 # also releases the run lock
