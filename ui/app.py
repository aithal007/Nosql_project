"""LogETL web interface, Phase 1 (Streamlit): MongoDB and Hive.

Start with:  APP=ui/app.py bash ui/run_ui.sh      then open http://localhost:8501

* Run          - choose ONE pipeline and a batch size, start the ETL, follow the batches,
                 then see the results of Q1, Q2 and Q3.
* Past results - open the results of any earlier run (read from PostgreSQL).

The default interface, with all four pipelines and the comparisons, is ui/app_full.py (Phase 2).
"""
from __future__ import annotations

import json
import math
import subprocess
import sys
from pathlib import Path

import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from logetl import spec  # noqa: E402
from logetl.config import load_config  # noqa: E402
from logetl.db import Store  # noqa: E402

st.set_page_config(page_title="LogETL", page_icon=":bar_chart:", layout="wide")
CFG = load_config()

# Phase 1 pipelines, in the order they are shown.
PIPELINES = tuple(p for p in ("mongodb", "hive") if p in spec.PIPELINES)
NAMES = {"mongodb": "MongoDB", "hive": "Apache Hive"}
ABOUT = {
    "mongodb": "Aggregation pipelines run inside the MongoDB server.",
    "hive": "HiveQL scripts that Hive compiles into MapReduce jobs on YARN.",
}
TOTAL_LINES = 3_461_613          # lines in the two official files (results/phase1/summary.txt)


def store() -> Store:
    s = Store(CFG.pg_dsn)
    s.ensure_schema()
    return s


def earlier_runtime(pipeline: str, batch_size: int) -> str:
    """How long earlier runs with the same settings took, from PostgreSQL."""
    rows = store()._all(
        "SELECT count(*) AS n, min(runtime_seconds) AS lo, max(runtime_seconds) AS hi FROM etl_run "
        "WHERE status = 'SUCCESS' AND label <> 'selftest' AND pipeline = %s AND batch_size = %s",
        (pipeline, batch_size))
    n, lo, hi = rows[0]["n"], rows[0]["lo"], rows[0]["hi"]
    if not n:
        return "No earlier run with this batch size."
    lo_m, hi_m = round(float(lo) / 60), round(float(hi) / 60)
    span = f"about {lo_m} min" if lo_m == hi_m else f"{lo_m} to {hi_m} min"
    return f"Earlier runs with this batch size took {span} ({n} run{'s' if n > 1 else ''})."


# ------------------------------------------------------------------ results of one run
def show_results(run_id: int) -> None:
    from logetl.report import ReportError, load_report
    try:
        d = load_report(store(), run_id)
    except ReportError as e:
        st.error(str(e))
        return
    r = d["run"]
    st.subheader(f"Run {r['run_id']}: {NAMES[r['pipeline']]}")
    c = st.columns([1, 1.1, 1, 1.4])
    c[0].metric("Runtime", f"{r['runtime_seconds']:.1f} s")
    c[1].metric("Batch size", f"{r['batch_size']:,}")
    c[2].metric(f"Batches (IDs 1 to {r['num_batches']})", f"{r['num_batches']}")
    c[3].metric("Average batch size", f"{float(r['avg_batch_size']):,.2f}")
    st.caption(f"{r['total_records']:,} records read: {r['valid_records']:,} valid, "
               f"{r['malformed_records']:,} malformed (counted, kept apart, not used by the queries). "
               "Runtime = from the first input read until the final results were committed to PostgreSQL.")

    tabs = st.tabs([f"{q}  {spec.QUERIES[q]['name']}" for q in spec.QUERY_IDS])
    for tab, qid in zip(tabs, spec.QUERY_IDS):
        with tab:
            e = d["execs"][qid]
            st.markdown(f"**{spec.QUERIES[qid]['name']}.** {spec.QUERIES[qid]['definition']}")
            st.caption(f"pipeline {r['pipeline']} · run {r['run_id']} · batch_id {e['batch_id']} "
                       f"(covers batches 1 to {e['batch_id']}) · query time {e['duration_seconds']:.1f} s · "
                       f"executed at {e['finished_at']:%Y-%m-%d %H:%M:%S} · {e['result_rows']:,} rows")
            cols = (["rank"] if qid == "Q2" else []) + list(spec.QUERIES[qid]["columns"])
            df = pd.DataFrame(d["results"][qid])[cols]
            st.dataframe(df, width="stretch", hide_index=True, height=420)


# ------------------------------------------------------------------ pages
def page_run() -> None:
    st.header("Run the ETL")
    left, right = st.columns([1, 1])
    with left:
        pipeline = st.radio("1. Choose the pipeline", PIPELINES,
                            format_func=NAMES.get,
                            captions=[ABOUT[p] for p in PIPELINES])
        batch_size = int(st.number_input("2. Batch size (records per batch)", min_value=1,
                                         value=1_000_000, step=100_000))
        go = st.button("Run ETL", type="primary")
    expected = math.ceil(TOTAL_LINES / batch_size)
    with right:
        st.info(f"The input ({TOTAL_LINES:,} lines) is cut into **{expected}** batch{'es' if expected > 1 else ''} of up to "
                f"{batch_size:,} lines.  \n{earlier_runtime(pipeline, batch_size)}  \n"
                "Stay on this page until the run finishes: leaving it stops the run.")
    if not go:
        return

    cmd = [sys.executable, "-m", "logetl", "run", "--pipeline", pipeline, "--batch-size", str(batch_size),
           "--snapshot-every", "0"]
    prog = st.progress(0.0, text="starting ...")
    with st.expander("Engine log", expanded=False):
        log_box = st.empty()
    lines: list[str] = []
    run_id, status = None, None
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    try:
        for line in proc.stdout:
            line = line.rstrip("\n")
            if line.startswith("@@PROGRESS "):
                ev = json.loads(line[len("@@PROGRESS "):])
                if ev["event"] == "run_started":
                    run_id = ev["run_id"]
                elif ev["event"] == "batch_done":
                    prog.progress(min(ev["batch_id"] / expected, 1.0) * 0.85,
                                  text=f"batch {ev['batch_id']} of {expected} done "
                                       f"({ev['records_so_far']:,} records)")
                elif ev["event"] == "query_done":
                    prog.progress(0.85 + 0.05 * spec.QUERY_IDS.index(ev["query_id"]) + 0.05,
                                  text=f"{ev['query_id']} {spec.QUERIES[ev['query_id']]['name']} done")
                elif ev["event"] == "run_finished":
                    status = ev["status"]
                continue
            lines.append(line)
            log_box.code("\n".join(lines[-25:]), language="text")
        proc.wait()
    finally:
        # Leaving or refreshing the page stops this script; stop the run too, or it keeps the run lock.
        # SIGTERM makes `logetl run` mark the run FAILED and release its staging and lock.
        if proc.poll() is None:
            proc.stdout.close()
            proc.terminate()
            try:
                proc.wait(timeout=60)
            except subprocess.TimeoutExpired:
                proc.kill()
    if status == "SUCCESS" and run_id:
        prog.progress(1.0, text="finished")
        st.success(f"Run {run_id} finished. Results are stored in PostgreSQL.")
        show_results(run_id)
    else:
        st.error(f"The run failed (exit code {proc.returncode}). Open 'Engine log' above to see why.")
        if lines:
            st.code("\n".join(lines[-10:]), language="text")


def page_results() -> None:
    st.header("Past results")
    runs = [r for r in store().list_runs(200)
            if r["status"] == "SUCCESS" and r["label"] != "selftest" and r["pipeline"] in PIPELINES]
    if not runs:
        st.info("No finished runs yet. Start one on the Run page.")
        return
    labels = {r["run_id"]: f"Run {r['run_id']} · {NAMES[r['pipeline']]} · batch size "
                           f"{r['batch_size']:,} · {float(r['runtime_seconds']):.0f} s · "
                           f"{r['started_at']:%Y-%m-%d %H:%M}" for r in runs}
    ids = list(labels)
    wanted = st.query_params.get("run")
    index = ids.index(int(wanted)) if wanted and wanted.isdecimal() and int(wanted) in ids else 0
    show_results(st.selectbox("Run", ids, index=index, format_func=labels.get))


PAGES = {"Run": page_run, "Past results": page_results}
with st.sidebar:
    st.title("LogETL")
    st.caption("NASA HTTP logs, July and August 1995  \nPhase 1: MongoDB and Hive")
    start = st.query_params.get("page", "Run")          # deep link, e.g. ?page=Past+results&run=25
    page = st.radio("Page", list(PAGES), index=list(PAGES).index(start) if start in PAGES else 0)
PAGES[page]()
