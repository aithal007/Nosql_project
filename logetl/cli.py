"""Command-line interface of the LogETL tool.

    logetl run --pipeline {pig,mapreduce,mongodb,hive} [--batch-size N] [--snapshot-every K]
    logetl menu                      interactive: pick ONE pipeline, run it, show the report
    logetl report [--run-id ID | --latest [--pipeline P]] [--all] [--html FILE]
    logetl runs                      list runs stored in PostgreSQL
    logetl verify [--batch-size N] [--runs ID ...] [--oracle]
    logetl status                    check services
    logetl experiment --batch-sizes 1000000 500000 ... [--pipelines ...] [--repeat R]
    logetl selftest                  edge-case fixture through all four pipelines vs. test oracle
"""
from __future__ import annotations

import argparse
import csv
import signal
import sys
from datetime import datetime
from pathlib import Path

from tabulate import tabulate

from logetl import __version__, spec
from logetl.config import PROJECT_ROOT, load_config


def _store(cfg):
    from logetl.db import Store
    s = Store(cfg.pg_dsn)
    s.ensure_schema()
    return s


# ------------------------------------------------------------------ commands
def _interrupt(signum, frame):
    raise KeyboardInterrupt


def cmd_run(args, cfg) -> int:
    from logetl.controller import RunInProgress, execute_run
    from logetl.engines.base import EngineNotReady
    signal.signal(signal.SIGTERM, _interrupt)    # the UI stops a run with SIGTERM: same path as Ctrl+C
    try:
        s = execute_run(cfg, args.pipeline, cfg.default_batch_size if args.batch_size is None else args.batch_size,
                        snapshot_every=args.snapshot_every, label=args.label)
    except (EngineNotReady, RunInProgress) as e:
        print(f"\n[not started] {e}", file=sys.stderr)
        return 3
    except KeyboardInterrupt:
        print("\n[interrupted] the run was stopped and is stored with status FAILED", file=sys.stderr)
        return 130
    except Exception as e:                       # details are in results/run_logs/run_<id>_<pipeline>.log
        print(f"\n[failed] {type(e).__name__}: {str(e)[:2000]}", file=sys.stderr)
        print("        see results/run_logs/ and  ./logetl.sh runs", file=sys.stderr)
        return 1
    print(f"\nDone. Show the report with:  ./logetl.sh report --run-id {s.run_id}")
    if args.report:
        return cmd_report(argparse.Namespace(run_id=s.run_id, latest=False, pipeline=None, all=False,
                                             html=None, batch_id=None), cfg)
    return 0


def cmd_report(args, cfg) -> int:
    from logetl.report import ReportError, load_report, render_text, write_html
    store = _store(cfg)
    run_id = args.run_id or store.latest_run_id(args.pipeline)
    if not run_id:
        print("no successful run found", file=sys.stderr)
        return 1
    try:
        d = load_report(store, run_id, args.batch_id)
    except ReportError as e:
        print(f"[report] {e}", file=sys.stderr)
        return 1
    print(render_text(d, all_rows=args.all))
    html_path = Path(args.html) if args.html else PROJECT_ROOT / "results" / "reports" / f"run_{run_id:05d}_{d['run']['pipeline']}.html"
    write_html(d, html_path)
    print(f"\nHTML report: {html_path}")
    return 0


def cmd_runs(args, cfg) -> int:
    rows = _store(cfg).list_runs(args.limit)
    table = [[r["run_id"], r["pipeline"], r["status"], r["label"], r["batch_size"], r["num_batches"],
              r["avg_batch_size"], r["total_records"], r["malformed_records"], r["runtime_seconds"],
              r["started_at"].astimezone().strftime("%Y-%m-%d %H:%M") if r["started_at"] else "-"]
             for r in rows]
    print(tabulate(table, headers=["run", "pipeline", "status", "label", "batch_size", "batches", "avg_batch",
                                   "records", "malformed", "runtime_s", "started"], tablefmt="simple"))
    return 0


def cmd_verify(args, cfg) -> int:
    from logetl.verify import compare, fingerprint, oracle_fingerprint
    store = _store(cfg)
    if args.runs:
        groups = [args.runs]
    else:
        # Compare runs of the same batch size only: the batch count differs between sizes by design.
        sizes = [args.batch_size] if args.batch_size else store.successful_batch_sizes(args.label)
        groups = []
        for size in sizes:
            latest = store.latest_successful_by_pipeline(size, args.label)
            groups.append([latest[p] for p in spec.PIPELINES if p in latest])
    groups = [g for g in groups if g]
    if not groups:
        print("no runs to compare", file=sys.stderr)
        return 1
    oracle = None
    if args.oracle:
        print("computing the independent test oracle from the raw files ...")
        oracle = oracle_fingerprint(cfg.input_files)
    headers = ["pipeline", "run", "batch_size", "accounting", "batches", "Q1", "Q2", "Q3"] + (["oracle"] if oracle else [])
    all_ok, compared = True, set(spec.PIPELINES)
    for ids in groups:
        fps = [fingerprint(store, i) for i in ids]
        ok, rows = compare(fps, oracle)
        all_ok = all_ok and ok
        compared &= {fp.pipeline for fp in fps}
        print(tabulate(rows, headers=headers, tablefmt="simple"), end="\n\n")
    if not all_ok:
        print("RESULT: MISMATCH FOUND")
    elif compared == set(spec.PIPELINES):
        print("RESULT: ALL PIPELINES EQUIVALENT")
    else:
        missing = ", ".join(p for p in spec.PIPELINES if p not in compared)
        print(f"RESULT: no difference found, but the comparison is incomplete: no run of {missing}")
    return 0 if all_ok else 2


def cmd_status(args, cfg) -> int:
    from logetl.engines import get_engine
    from logetl.engines.base import EngineNotReady
    from logetl.shell import RunLog
    log = RunLog(None, echo=False)
    rows = []
    try:
        s = _store(cfg)
        s.close()
        rows.append(["postgresql", "UP", cfg.pg_dsn.split("password")[0].strip()])
    except Exception as e:
        rows.append(["postgresql", "DOWN", str(e)[:80]])
    for p in spec.PIPELINES:
        try:
            eng = get_engine(p, cfg, log)
            eng.check_ready()
            rows.append([p, "READY", eng.describe()[:110]])
            eng.close()
        except (EngineNotReady, Exception) as e:
            rows.append([p, "NOT READY", str(e)[:110]])
    print(tabulate(rows, headers=["component", "state", "details"], tablefmt="simple"))
    return 0


def cmd_menu(args, cfg) -> int:
    print(f"\nLogETL {__version__} - Multi-Pipeline ETL & Reporting for NASA web-server logs\n")
    for i, p in enumerate(spec.PIPELINES, 1):
        print(f"  [{i}] {spec.PIPELINE_LABELS[p]}")
    choice = input(f"\nSelect exactly ONE execution pipeline [1-{len(spec.PIPELINES)}]: ").strip()
    if choice not in {str(i) for i in range(1, len(spec.PIPELINES) + 1)}:
        print("invalid choice")
        return 1
    pipeline = spec.PIPELINES[int(choice) - 1]
    bs = input(f"Batch size (records per batch) [{cfg.default_batch_size}]: ").strip()
    digits = bs.replace(",", "").replace("_", "")
    if bs and not (digits.isdecimal() and int(digits) > 0):
        print("invalid batch size: enter a whole number of 1 or more")
        return 1
    batch_size = int(digits) if bs else cfg.default_batch_size
    return cmd_run(argparse.Namespace(pipeline=pipeline, batch_size=batch_size, snapshot_every=None,
                                      label="manual", report=True), cfg)


def cmd_experiment(args, cfg) -> int:
    from logetl.controller import execute_run
    out_dir = PROJECT_ROOT / "results" / "experiments"
    out_dir.mkdir(parents=True, exist_ok=True)
    csv_path = out_dir / "runs.csv"
    new = not csv_path.exists()
    with open(csv_path, "a", newline="") as fh:
        w = csv.writer(fh)
        if new:
            w.writerow(["timestamp", "run_id", "pipeline", "batch_size", "num_batches", "avg_batch_size",
                        "total_records", "malformed", "runtime_seconds"])
        failures = 0
        for rep in range(args.repeat):
            for bs in args.batch_sizes:
                for p in args.pipelines:
                    print(f"\n### experiment: pipeline={p} batch_size={bs} repeat={rep + 1}/{args.repeat}", flush=True)
                    try:
                        s = execute_run(cfg, p, bs, snapshot_every=0, label="experiment")
                    except Exception as e:          # keep going: one failed run must not stop the matrix
                        failures += 1
                        print(f"### FAILED: pipeline={p} batch_size={bs}: {e}", flush=True)
                        continue
                    w.writerow([datetime.now().isoformat(timespec="seconds"), s.run_id, p, bs, s.num_batches,
                                f"{s.avg_batch_size:.2f}", s.total_records, s.malformed_records,
                                f"{s.runtime_seconds:.3f}"])
                    fh.flush()
    print(f"\nexperiment log: {csv_path}  (failed runs: {failures})")
    return 0 if failures == 0 else 2


def cmd_selftest(args, cfg) -> int:
    """Edge-case fixture through every pipeline; compare with the test oracle."""
    from logetl.controller import execute_run
    from logetl.verify import compare, fingerprint
    sys.path.insert(0, str(PROJECT_ROOT))
    from tests.reference_oracle import compute_files
    fixture = PROJECT_ROOT / "tests" / "fixtures" / "edge_cases.log"
    expected = compute_files([fixture])
    oracle = {"accounting": (expected["total"], expected["valid"], expected["malformed"]),
              "Q1": [(str(d), s, c, b) for d, s, c, b in expected["Q1"]],
              "Q2": [(i, p, c, b, h) for i, (p, c, b, h) in enumerate(expected["Q2"], 1)],
              "Q3": [(str(d), h, e, t, r, hs) for d, h, e, t, r, hs in expected["Q3"]]}
    store = _store(cfg)
    ids = []
    for p in args.pipelines:
        print(f"\n### selftest: {p} (fixture {fixture.name}, batch size {args.batch_size}, snapshot every 2)")
        s = execute_run(cfg, p, args.batch_size, snapshot_every=2, input_files=[fixture], label="selftest")
        ids.append(s.run_id)
    ok, rows = compare([fingerprint(store, i) for i in ids], oracle)
    print(tabulate(rows, headers=["pipeline", "run", "batch_size", "accounting", "batches", "Q1", "Q2", "Q3",
                                  "oracle"], tablefmt="simple"))
    print("\nSELFTEST:", "PASS" if ok else "FAIL")
    return 0 if ok else 2


# ------------------------------------------------------------------ parser
def _not_negative(text: str) -> int:
    n = int(text)
    if n < 0:
        raise argparse.ArgumentTypeError("must be 0 or more")
    return n


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="logetl", description="Multi-pipeline ETL & reporting for web-server logs")
    p.add_argument("--config", help="path to logetl.toml")
    p.add_argument("--version", action="version", version=f"logetl {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    r = sub.add_parser("run", help="execute the complete ETL flow with ONE selected pipeline")
    r.add_argument("--pipeline", "-p", required=True, choices=spec.PIPELINES)
    r.add_argument("--batch-size", "-b", type=int, help="input records per batch (default from config)")
    r.add_argument("--snapshot-every", type=_not_negative, default=None, metavar="K",
                   help="also emit cumulative result snapshots every K batches (0 = final only)")
    r.add_argument("--label", default="manual", choices=["manual", "experiment", "phase2", "demo"])
    r.add_argument("--report", action="store_true", help="print the report after the run")
    r.set_defaults(func=cmd_run)

    sub.add_parser("menu", help="interactive pipeline selection").set_defaults(func=cmd_menu)

    rp = sub.add_parser("report", help="show stored results + execution metadata of a run")
    rp.add_argument("--run-id", type=int)
    rp.add_argument("--latest", action="store_true")
    rp.add_argument("--pipeline", choices=spec.PIPELINES)
    rp.add_argument("--batch-id", type=int, help="result snapshot to show (default: final)")
    rp.add_argument("--all", action="store_true", help="print every result row")
    rp.add_argument("--html", help="write the HTML report to this path")
    rp.set_defaults(func=cmd_report)

    rs = sub.add_parser("runs", help="list runs")
    rs.add_argument("--limit", type=int, default=40)
    rs.set_defaults(func=cmd_runs)

    v = sub.add_parser("verify", help="check that all pipelines produced identical results")
    v.add_argument("--batch-size", type=int)
    v.add_argument("--label", choices=["manual", "experiment", "phase2", "demo"])
    v.add_argument("--runs", type=int, nargs="+")
    v.add_argument("--oracle", action="store_true", help="also compare with the independent test oracle")
    v.set_defaults(func=cmd_verify)

    sub.add_parser("status", help="check services and engines").set_defaults(func=cmd_status)

    e = sub.add_parser("experiment", help="run pipelines x batch sizes and log runtimes")
    e.add_argument("--batch-sizes", type=int, nargs="+", required=True)
    e.add_argument("--pipelines", nargs="+", default=list(spec.PIPELINES), choices=spec.PIPELINES)
    e.add_argument("--repeat", type=int, default=1)
    e.set_defaults(func=cmd_experiment)

    t = sub.add_parser("selftest", help="edge-case fixture through all pipelines vs. test oracle")
    t.add_argument("--pipelines", nargs="+", default=list(spec.PIPELINES), choices=spec.PIPELINES)
    t.add_argument("--batch-size", type=int, default=10)
    t.set_defaults(func=cmd_selftest)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    cfg = load_config(args.config)
    try:
        return args.func(args, cfg)
    except Exception as e:
        if type(e).__module__.startswith("psycopg"):
            print(f"[postgresql] cannot use the reporting database: {str(e).strip()[:300]}\n"
                  "             start it with:  sudo service postgresql start\n"
                  "             first time on this machine:  sudo bash setup/setup_postgres.sh", file=sys.stderr)
            return 4
        raise
