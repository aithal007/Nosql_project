"""Export sample outputs for the submission into results/sample_outputs/:

  * report_<pipeline>.txt / .html   full reports of the latest run of each pipeline
  * <pipeline>_q1|q2|q3.csv          final result tables as stored in PostgreSQL
  * verify.txt                       cross-pipeline equivalence (+ test oracle)
  * verify_all_runs.txt              EVERY successful full-data run vs. the test oracle, grouped by batch size
  * runs.txt                        every run stored in PostgreSQL
  * logetl_postgres_dump.sql.gz      pg_dump of the reporting database (schema + data)

    python scripts/export_sample_outputs.py [--batch-size 500000] [--label phase2]
"""
from __future__ import annotations

import argparse
import contextlib
import csv
import gzip
import io
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from tabulate import tabulate  # noqa: E402

from logetl import spec  # noqa: E402
from logetl.config import load_config  # noqa: E402
from logetl.db import Store  # noqa: E402
from logetl.report import load_report, render_text, write_html  # noqa: E402
from logetl.verify import compare, fingerprint, oracle_fingerprint  # noqa: E402

OUT = ROOT / "results" / "sample_outputs"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--batch-size", type=int, default=500_000)
    ap.add_argument("--label", default="phase2")
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)
    cfg = load_config()
    store = Store(cfg.pg_dsn)
    latest = store.latest_successful_by_pipeline(args.batch_size, args.label)
    for p in spec.PIPELINES:
        if p not in latest:
            print(f"[skip] no run for {p}")
            continue
        run_id = latest[p]
        d = load_report(store, run_id)
        (OUT / f"report_{p}.txt").write_text(render_text(d, all_rows=True), encoding="utf-8")
        write_html(d, OUT / f"report_{p}.html")
        for q in spec.QUERY_IDS:
            rows = d["results"][q]
            with open(OUT / f"{p}_{q.lower()}.csv", "w", newline="", encoding="utf-8") as fh:
                w = csv.writer(fh)
                cols = list(rows[0].keys())
                w.writerow(cols)
                for r in rows:
                    w.writerow([r[c] for c in cols])
        print(f"[ok] {p}: run {run_id}")
    headers = ["pipeline", "run", "batch_size", "accounting", "batches", "Q1", "Q2", "Q3", "oracle"]
    oracle = oracle_fingerprint(cfg.input_files)
    ids = [latest[p] for p in spec.PIPELINES if p in latest]
    ok, rows = compare([fingerprint(store, i) for i in ids], oracle)
    text = tabulate(rows, headers=headers, tablefmt="simple")
    (OUT / "verify.txt").write_text(text + "\n\nRESULT: " + ("ALL PIPELINES EQUIVALENT" if ok else "MISMATCH") + "\n",
                                    encoding="utf-8")
    # every successful full-data run (any label, any batch size): runs with the same batch size must be identical
    # to each other (accounting, batch layout, Q1-Q3), and every single run must equal the test oracle
    full = [r for r in store.successful_runs() if r["total_records"] == oracle["accounting"][0]]
    sections, all_ok = [], True
    for bs in sorted({r["batch_size"] for r in full}, reverse=True):
        group = [r["run_id"] for r in full if r["batch_size"] == bs]
        g_ok, g_rows = compare([fingerprint(store, i) for i in group], oracle)
        all_ok &= g_ok
        sections.append(f"batch size {bs:,} ({len(group)} runs)\n" + tabulate(g_rows, headers=headers, tablefmt="simple"))
    (OUT / "verify_all_runs.txt").write_text(
        f"All {len(full)} successful full-data runs stored in PostgreSQL, grouped by batch size.\n\n"
        + "\n\n".join(sections)
        + "\n\nRESULT: " + ("EVERY RUN EQUALS THE TEST ORACLE" if all_ok else "MISMATCH FOUND") + "\n", encoding="utf-8")
    print(f"all full-data runs vs. oracle: {len(full)} runs -> {'OK' if all_ok else 'MISMATCH'}")
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        from logetl.cli import main as cli_main
        cli_main(["runs", "--limit", "200"])
    (OUT / "runs.txt").write_text(buf.getvalue(), encoding="utf-8")
    dump = subprocess.run(["pg_dump", "--no-owner", "--dbname", cfg.pg_dsn],
                          capture_output=True, check=True).stdout
    with gzip.open(OUT / "logetl_postgres_dump.sql.gz", "wb") as fh:
        fh.write(dump)
    print(text)
    print(f"\nwritten to {OUT}")


if __name__ == "__main__":
    main()
