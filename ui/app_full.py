"""LogETL web interface (Streamlit): all four pipelines, live runs, reports, comparison.

Start with:  bash ui/run_ui.sh      then open http://localhost:8501

Pages (one per part of the demo):
* Overview  - the task, the dataset, the architecture, the three queries, the four engines.
* Run       - choose exactly ONE pipeline and a batch size, run the ETL live, see where the
              results land in PostgreSQL, then the report.
* Results   - the report of any stored run: runtime, batch statistics, Q1/Q2/Q3 with metadata.
* Engines   - how one engine does the work: data flow, the real code, its measured numbers.
* Compare   - runtime vs batch size, two engines head to head and why, where the time goes,
              and the check that all four engines return identical rows.
* System    - which services are up.

Every number on these pages is read from PostgreSQL or from files the scripts in scripts/ wrote.
"""
from __future__ import annotations

import html
import json
import math
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse

import altair as alt
import numpy as np
import pandas as pd
import psycopg
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from logetl import spec  # noqa: E402
from logetl.config import load_config  # noqa: E402
from logetl.db import Store  # noqa: E402

st.set_page_config(page_title="LogETL", page_icon=":material/hub:", layout="wide",
                   initial_sidebar_state="expanded")
CFG = load_config()

# ---------------------------------------------------------------------------- engines
ORDER = ("pig", "mapreduce", "hive", "mongodb")          # presentation order (speaker 1..4)
SHORT = {"pig": "Pig", "mapreduce": "MapReduce", "hive": "Hive", "mongodb": "MongoDB"}
COLOR = {"pig": "#B03A7A", "mapreduce": "#2B6CB0", "hive": "#B4741A", "mongodb": "#2F7D4F"}
SHAPE = {"pig": "square", "mapreduce": "circle", "hive": "triangle-up", "mongodb": "diamond"}
PG = "#6A4C93"

ENGINE = {
    "pig": {
        "model": "Pig Latin dataflow scripts, compiled into MapReduce jobs on YARN",
        "one_line": "Short dataflow scripts; Pig plans the MapReduce jobs.",
        "flow": ["Raw batch copied to HDFS", "etl_batch.pig: REGEX_EXTRACT_ALL, SPLIT valid / malformed",
                 "parsed/ and malformed/ files on HDFS", "Q1-Q3 scripts over batches 1..k",
                 "Pig compiles them to MapReduce on YARN", "Result rows to PostgreSQL"],
        "special": ["The whole ETL of a batch is one short script: match the line, split the request, "
                    "derive date, hour and bytes, `SPLIT` into valid and malformed.",
                    "Queries are dataflow steps: `GROUP`, a nested `DISTINCT` for unique hosts, "
                    "`ORDER BY ... LIMIT 20`.",
                    "Pig decides how many MapReduce jobs a script needs; we never write a mapper."],
        "fast": "Far less code than hand-written MapReduce, and Pig does the job plumbing.",
        "slow": "Every script pays Pig's start-up and planning, and the plan it generates has more "
                "stages than the jobs we tuned by hand in Java.",
        "etl": ("pig/etl_batch.pig", "sql"), "q2": ("pig/q2_top_resources.pig", "sql"),
        "src": ("pig", "*.pig"),
    },
    "mapreduce": {
        "model": "Hand-written Java map and reduce jobs on YARN",
        "one_line": "Our own Java jobs: full control, most code.",
        "flow": ["Raw batch copied to HDFS", "ParseBatchJob (map-only): parse, split, count",
                 "parsed/ and malformed/ files + Hadoop counters", "Q1 DailyTrafficJob · Q2 TopResourcesJob x2 · "
                 "Q3 HourlyErrorsJob", "Result rows to PostgreSQL"],
        "special": ["ETL is a map-only job: no shuffle at all, counters report total / valid / malformed.",
                    "Q1 uses a combiner, so most counting happens before the shuffle.",
                    "Q2 is two chained jobs: a secondary sort on (path, host) counts distinct hosts without "
                    "keeping sets in memory, then a top-20 `TreeSet` per mapper and one reducer."],
        "fast": "No query planner and no extra stages: exactly the jobs we wrote, with combiners and "
                "secondary sort keeping the shuffle small.",
        "slow": "Every batch still launches a YARN job (containers, JVMs, HDFS writes), and it is by far "
                "the most code to write and maintain.",
        "etl": ("mapreduce/src/main/java/edu/das839/logetl/mr/ParseBatchJob.java", "java"),
        "q2": ("mapreduce/src/main/java/edu/das839/logetl/mr/TopResourcesJob.java", "java"),
        "src": ("mapreduce/src", "*.java"),
    },
    "hive": {
        "model": "HiveQL (SQL) over partitioned ORC tables, run as MapReduce jobs on YARN",
        "one_line": "Plain SQL over tables; Hive compiles it to MapReduce.",
        "flow": ["Raw batch copied to HDFS", "Becomes a partition of external table raw_logs",
                 "One multi-insert: RLIKE + regexp_extract", "ORC tables parsed_logs, malformed_logs, batch_stats",
                 "Q1-Q3 HiveQL compiled to MapReduce on YARN", "Result rows to PostgreSQL"],
        "special": ["Schema on read: the raw batch file is never rewritten, it is attached as a partition "
                    "of `raw_logs (line STRING)`.",
                    "One multi-insert reads the batch once and writes three tables: parsed, malformed "
                    "and the batch statistics.",
                    "The queries are ordinary SQL (`GROUP BY`, `COUNT(DISTINCT host)`, `ORDER BY ... LIMIT 20`) "
                    "over the partitions `batch_id <= k`."],
        "fast": "The shortest, most readable query code; tables, partitions and the planner come for free.",
        "slow": "Each batch starts a Hive session (start-up, metastore, compile), runs MapReduce jobs and "
                "writes three ORC tables. That fixed cost is paid per batch, so small batches hurt Hive most.",
        "etl": ("hive/etl_batch.hql", "sql"), "q2": ("hive/q2_top_resources.hql", "sql"),
        "src": ("hive", "*.hql"),
    },
    "mongodb": {
        "model": "Aggregation pipelines inside one MongoDB server",
        "one_line": "Aggregation pipelines inside a server that is already running.",
        "flow": ["Raw lines bulk-inserted into a staging collection", "Aggregation: $regexFind, $cond, $toInt ...",
                 "$merge into the indexed parsed collection", "Q1-Q3 aggregation pipelines ($group, $sort, $limit)",
                 "Result rows to PostgreSQL"],
        "special": ["Parsing runs inside `mongod`: `$regexFind` with the same whole-line regex, `$cond` for "
                    "valid / malformed, `$merge` into the parsed collection.",
                    "No job is launched per batch: a batch is just more documents in one collection.",
                    "Q2 groups twice, (path, host) then path, which gives an exact distinct-host count "
                    "without building large arrays."],
        "fast": "The server is already up: no job, JVM or container to start per batch, so more batches "
                "add almost nothing.",
        "slow": "Everything runs in one server process on one machine; it cannot spread the work over a "
                "cluster the way the Hadoop engines can.",
        "etl": ("mongodb/etl_parse_batch.json", "json"), "q2": ("mongodb/q2_top_resources.json", "json"),
        "src": ("mongodb", "*.json"),
    },
}
QUERY_SHORT = {"Q1": "Daily traffic", "Q2": "Top resources", "Q3": "Hourly errors"}

# ---------------------------------------------------------------------------- style
CSS = """
<style>
:root { --muted: rgba(128,128,128,.95); --line: rgba(128,128,128,.28); --soft: rgba(128,128,128,.08); }
.block-container { padding-top: 2.2rem; max-width: 1320px; }
h1, h2, h3 { letter-spacing: -0.01em; }
.hero { background: linear-gradient(120deg, #0b1220 0%, #1e1b4b 55%, #3b2a6b 100%); color: #fff;
        border-radius: 18px; padding: 26px 30px 22px; margin-bottom: 14px; }
.hero h1 { color: #fff; font-size: 2.2rem; margin: 0 0 4px; padding: 0; }
.hero p { color: #cbd5e1; margin: 0 0 12px; font-size: 1.02rem; }
.chip { display: inline-block; padding: 3px 12px; border-radius: 999px; font-weight: 600;
        font-size: .82rem; color: #fff; margin: 0 6px 4px 0; }
.chip.dim { opacity: .35; }
.flow { display: flex; align-items: stretch; gap: 4px; flex-wrap: wrap; margin: 6px 0 4px; }
.flow .step { flex: 1 1 130px; border: 1.5px solid var(--line); border-top: 4px solid; border-radius: 10px;
              padding: 9px 11px; background: var(--soft); font-size: .86rem; line-height: 1.3; }
.flow .step .t { display: block; font-weight: 700; font-size: .72rem; text-transform: uppercase; letter-spacing: .06em;
                color: var(--muted); margin-bottom: 3px; }
.flow .arrow { align-self: center; font-size: 1.2rem; color: var(--muted); padding: 0 1px; }
.vsteps { margin: 6px 0 4px; }
.vsteps div { display: flex; gap: 10px; align-items: baseline; padding: 5px 0; border-bottom: 1px dashed var(--line); font-size: .9rem; }
.vsteps span { flex: 0 0 22px; height: 22px; border-radius: 50%; color: #fff; font-size: .75rem; font-weight: 700; display: inline-flex; align-items: center; justify-content: center; }
.arch .step { flex: 1 1 150px; }
.arch .step:nth-child(5) { flex: 1.5 1 240px; }
.note { font-size: .84rem; color: var(--muted); margin-top: 4px; }
.callout { border-left: 4px solid; background: var(--soft); padding: 10px 14px; border-radius: 8px;
           margin: 4px 0 10px; font-size: .95rem; }
.stages { display: flex; gap: 6px; flex-wrap: wrap; margin: 4px 0 8px; }
.stages div { flex: 1 1 100px; text-align: center; padding: 8px 6px; border-radius: 8px; font-size: .84rem;
              font-weight: 600; border: 1.5px solid var(--line); color: var(--muted); }
.stages .done { background: rgba(34,197,94,.14); border-color: #22c55e; color: inherit; }
.stages .active { background: rgba(124,92,196,.22); border-color: #7C5CC4; color: inherit;
                  animation: pulse 1.6s ease-in-out infinite; }
@keyframes pulse { 50% { box-shadow: 0 0 0 4px rgba(124,92,196,.25); } }
.verdict { border-radius: 12px; padding: 14px 18px; background: var(--soft); border: 1px solid var(--line);
           font-size: .98rem; line-height: 1.55; }
.verdict b.win { color: #22c55e; }
.eng-head { border-radius: 14px; padding: 16px 20px; color: #fff; margin-bottom: 10px; }
.eng-head h2 { color: #fff; margin: 0; padding: 0; font-size: 1.6rem; }
.eng-head p { color: #f1f5f9; margin: 2px 0 0; }
.ok-badge { display: inline-block; background: #dcfce7; color: #166534; border-radius: 999px;
            padding: 2px 10px; font-weight: 700; font-size: .82rem; }
.dot { margin-right: 6px; font-size: .9rem; }
</style>
"""
st.html(CSS)


def esc(s: str) -> str:
    return html.escape(str(s))


def chip(p: str, dim: bool = False) -> str:
    return f'<span class="chip{" dim" if dim else ""}" style="background:{COLOR[p]}">{SHORT[p]}</span>'


def flow_html(steps: list[str], color: str, titles: list[str] | None = None, extra_cls: str = "") -> str:
    boxes = []
    for i, s in enumerate(steps):
        t = f'<span class="t">{esc(titles[i])}</span>' if titles else f'<span class="t">step {i + 1}</span>'
        boxes.append(f'<div class="step" style="border-top-color:{color}">{t}{s}</div>')
    return f'<div class="flow {extra_cls}">' + '<div class="arrow">&rarr;</div>'.join(boxes) + "</div>"


def vsteps_html(steps: list[str], color: str) -> str:
    return '<div class="vsteps">' + "".join(f'<div><span style="background:{color}">{i}</span>{esc(s)}</div>'
                                            for i, s in enumerate(steps, 1)) + "</div>"


def callout(text: str, color: str = PG) -> None:
    st.html(f'<div class="callout" style="border-left-color:{color}">{text}</div>')


def pscale() -> alt.Scale:
    return alt.Scale(domain=[SHORT[p] for p in ORDER], range=[COLOR[p] for p in ORDER])


def kfmt(n: int) -> str:
    return f"{n // 1000:,}k" if n % 1000 == 0 and n < 1_000_000 else (f"{n / 1e6:g}M" if n % 100_000 == 0 else f"{n:,}")


# ---------------------------------------------------------------------------- data access
@contextmanager
def db():
    s = Store(CFG.pg_dsn)
    try:
        yield s
    finally:
        s.close()


@st.cache_resource
def _schema_ready() -> bool:
    with db() as s:
        s.ensure_schema()
    return True


def q(sql: str, params=()) -> list[dict]:
    _schema_ready()
    with db() as s:
        return s._all(sql, params)


@st.cache_data(ttl=3600)
def dataset_profile() -> dict:
    p = ROOT / "results" / "dataset_profile.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


@st.cache_data(ttl=3600)
def first_raw_line() -> str | None:
    import gzip
    for f in CFG.input_files:
        if f.exists():
            with gzip.open(f, "rb") as fh:
                return fh.readline().rstrip(b"\r\n").decode("utf-8", errors="replace")
    return None


def total_lines() -> int:
    return int(dataset_profile().get("total_records") or 3_461_613)


@st.cache_data(ttl=3600)
def oracle_summary() -> tuple[int, bool] | None:
    """(number of runs checked, all equal) from results/sample_outputs/verify_all_runs.txt."""
    p = ROOT / "results" / "sample_outputs" / "verify_all_runs.txt"
    if not p.exists():
        return None
    text = p.read_text(encoding="utf-8")
    first = text.splitlines()[0].split()
    n = int(first[1]) if len(first) > 1 and first[1].isdigit() else 0
    return n, "EVERY RUN EQUALS THE TEST ORACLE" in text


@st.cache_data(ttl=3600)
def code_lines(p: str) -> int:
    folder, pattern = ENGINE[p]["src"]
    n = 0
    for f in sorted((ROOT / "pipelines" / folder).rglob(pattern)):
        for line in f.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s and not s.startswith(("--", "//", "/*", "*", "#")):
                n += 1
    return n


@st.cache_data(ttl=30)
def runs_df() -> pd.DataFrame:
    rows = q("SELECT * FROM v_run_overview WHERE label <> 'selftest' ORDER BY run_id DESC LIMIT 500")
    return pd.DataFrame(rows)


@st.cache_data(ttl=60)
def experiment_runs() -> pd.DataFrame:
    """One row per stored full-data experiment run: runtime split into ETL and query time.

    Uses the runs labelled 'phase2' (the measured matrix); without them, every successful full-data run."""
    label = "phase2" if q("SELECT 1 FROM etl_run WHERE label='phase2' AND status='SUCCESS' LIMIT 1") else None
    cond = "r.label = 'phase2'" if label else "r.label <> 'selftest'"
    rows = q(f"""
        SELECT r.run_id, r.pipeline, r.batch_size, r.num_batches, r.runtime_seconds::float AS runtime,
               (SELECT sum(b.duration_seconds) FROM etl_batch b WHERE b.run_id = r.run_id)::float AS etl_s,
               (SELECT sum(x.duration_seconds) FROM query_execution x
                 WHERE x.run_id = r.run_id AND x.batch_id = r.num_batches)::float AS queries_s,
               (SELECT x.duration_seconds FROM query_execution x
                 WHERE x.run_id = r.run_id AND x.batch_id = r.num_batches AND x.query_id='Q1')::float AS q1,
               (SELECT x.duration_seconds FROM query_execution x
                 WHERE x.run_id = r.run_id AND x.batch_id = r.num_batches AND x.query_id='Q2')::float AS q2,
               (SELECT x.duration_seconds FROM query_execution x
                 WHERE x.run_id = r.run_id AND x.batch_id = r.num_batches AND x.query_id='Q3')::float AS q3
        FROM etl_run r
        WHERE r.status = 'SUCCESS' AND {cond} AND r.total_records = %s
        ORDER BY r.run_id""", (total_lines(),))
    return pd.DataFrame(rows)


@st.cache_data(ttl=60)
def experiment_summary() -> pd.DataFrame:
    df = experiment_runs()
    if df.empty:
        return df
    g = df.groupby(["pipeline", "batch_size"])
    out = g.agg(runs=("run_id", "count"), batches=("num_batches", "max"), runtime=("runtime", "mean"),
                runtime_min=("runtime", "min"), runtime_max=("runtime", "max"), etl_s=("etl_s", "mean"),
                queries_s=("queries_s", "mean"), q1=("q1", "mean"), q2=("q2", "mean"), q3=("q3", "mean")).reset_index()
    out["engine"] = out["pipeline"].map(SHORT)
    out["other_s"] = (out["runtime"] - out["etl_s"] - out["queries_s"]).clip(lower=0)
    out["per_batch_s"] = out["etl_s"] / out["batches"]
    return out


@st.cache_data(ttl=60)
def batch_cost_fit() -> dict[str, tuple[float, float]]:
    """runtime = fixed + per_batch * batches, least squares over the batch sizes measured (per engine)."""
    s = experiment_summary()
    fit = {}
    if s.empty:                      # a fresh database has no stored runs yet
        return fit
    for p in ORDER:
        d = s[s.pipeline == p]
        if len(d) >= 2:
            slope, icept = np.polyfit(d["batches"].astype(float), d["runtime"].astype(float), 1)
            fit[p] = (float(icept), float(slope))
    return fit


def stored_runtime(p: str, batch_size: int) -> tuple[float, int] | None:
    rows = q("SELECT avg(runtime_seconds)::float AS m, count(*) AS n FROM etl_run WHERE status='SUCCESS' "
             "AND label <> 'selftest' AND pipeline=%s AND batch_size=%s AND total_records=%s",
             (p, batch_size, total_lines()))
    return (rows[0]["m"], rows[0]["n"]) if rows and rows[0]["n"] else None


# ---------------------------------------------------------------------------- report of one run
def run_insights(qid: str, df: pd.DataFrame, valid: int, results: dict) -> str:
    if df.empty:
        return "No rows."
    if qid == "Q1":
        per_day = df.groupby(pd.to_datetime(df["log_date"].astype(str)))["request_count"].sum()
        q3 = pd.DataFrame(results.get("Q3") or [])
        hours = (q3.groupby(pd.to_datetime(q3["log_date"].astype(str)))["log_hour"].nunique()
                 if not q3.empty else pd.Series(dtype=int))
        full = per_day[[hours.get(day, 24) == 24 for day in per_day.index]]
        missing = [d for d in pd.date_range(per_day.index.min(), per_day.index.max()) if d not in per_day.index]
        top, low = per_day.idxmax(), (full if len(full) else per_day).idxmin()
        ok = df.loc[df.status_code == 200, "request_count"].sum() / per_day.sum()
        gap = (f" No log data at all for {', '.join(f'{d:%d %b}' for d in missing)}." if missing else "")
        return (f"Busiest day <b>{top:%a %d %b %Y}</b> with <b>{int(per_day[top]):,}</b> requests; quietest full day "
                f"<b>{low:%a %d %b}</b> ({int(per_day[low]):,}). <b>{ok:.1%}</b> of all requests returned 200 OK. "
                f"{len(per_day)} days have data.{gap}")
    if qid == "Q2":
        t = df.iloc[0]
        share = df["request_count"].sum() / valid if valid else 0
        return (f"Most requested: <code>{esc(t.resource_path)}</code> with <b>{int(t.request_count):,}</b> requests "
                f"from <b>{int(t.distinct_host_count):,}</b> distinct hosts. These 20 paths alone are "
                f"<b>{share:.1%}</b> of all valid requests.")
    err, tot = df["error_request_count"].sum(), df["total_request_count"].sum()
    peak = df.loc[df["error_rate"].astype(float).idxmax()]
    by_hour = df.groupby("log_hour")[["error_request_count", "total_request_count"]].sum()
    h = (by_hour.error_request_count / by_hour.total_request_count).idxmax()
    return (f"Overall error rate <b>{err / tot:.2%}</b> ({int(err):,} of {int(tot):,} requests had status 400-599). "
            f"Across all days the worst hour of the day is <b>{int(h):02d}:00</b>; the single worst hour is "
            f"<b>{peak.log_date} {int(peak.log_hour):02d}:00</b> at <b>{float(peak.error_rate):.1%}</b>.")


def query_chart(qid: str, df: pd.DataFrame, color: str) -> alt.Chart:
    if qid == "Q1":
        d = df.assign(status=df["status_code"].astype(str), log_date=pd.to_datetime(df["log_date"].astype(str)))
        top = d.groupby("status")["request_count"].sum().sort_values(ascending=False).index[:4].tolist()
        d["status"] = d["status"].where(d["status"].isin(top), "other")
        order = top + ["other"]
        pal = [color, "#94a3b8", "#cbd5e1", "#f59e0b", "#e11d48"][:len(order)]
        return alt.Chart(d).mark_bar().encode(
            x=alt.X("yearmonthdate(log_date):T", title=None),
            y=alt.Y("sum(request_count):Q", title="requests per day"),
            color=alt.Color("status:N", title="status", scale=alt.Scale(domain=order, range=pal), sort=order),
            order=alt.Order("status_rank:Q"),
            tooltip=[alt.Tooltip("yearmonthdate(log_date):T", title="date"), "status:N",
                     alt.Tooltip("sum(request_count):Q", title="requests", format=",")],
        ).transform_calculate(status_rank=f"indexof({json.dumps(order)}, datum.status)").properties(height=280)
    if qid == "Q2":
        return alt.Chart(df).mark_bar(color=color, cornerRadiusEnd=3).encode(
            y=alt.Y("resource_path:N", sort="-x", title=None, axis=alt.Axis(labelLimit=380)),
            x=alt.X("request_count:Q", title="requests"),
            tooltip=["rank", "resource_path", alt.Tooltip("request_count:Q", format=","),
                     alt.Tooltip("distinct_host_count:Q", format=","), alt.Tooltip("total_bytes:Q", format=",")],
        ).properties(height=470)
    d = df.assign(when=pd.to_datetime(df["log_date"].astype(str)) + pd.to_timedelta(df["log_hour"], unit="h"),
                  error_rate=df["error_rate"].astype(float))
    return alt.Chart(d).mark_line(strokeWidth=1, color=color).encode(
        x=alt.X("when:T", title=None), y=alt.Y("error_rate:Q", title="error rate", axis=alt.Axis(format="%")),
        tooltip=[alt.Tooltip("when:T", format="%d %b %H:00"), alt.Tooltip("error_rate:Q", format=".2%"),
                 "error_request_count", "total_request_count", "distinct_error_hosts"],
    ).properties(height=280)


def show_report(run_id: int) -> None:
    from logetl.report import ReportError, _metadata_rows, load_report
    _schema_ready()
    with db() as s:
        try:
            d = load_report(s, run_id)
        except ReportError as e:
            st.error(str(e))
            return
    r = d["run"]
    p = r["pipeline"]
    st.html(f'<div style="display:flex;align-items:center;gap:10px;margin:6px 0 2px">{chip(p)}'
            f'<span style="font-size:1.35rem;font-weight:700">Run {r["run_id"]}</span>'
            f'<span style="color:#64748b">{esc(spec.PIPELINE_LABELS[p])} · started '
            f'{r["started_at"]:%Y-%m-%d %H:%M:%S}</span></div>')
    c = st.columns([1, 1.05, 0.75, 1.35, 1.15])
    c[0].metric("Runtime", f"{float(r['runtime_seconds']):,.1f} s", border=True,
                help="From the first input read until the final results were committed to PostgreSQL.")
    c[1].metric("Batch size", f"{r['batch_size']:,}", border=True)
    c[2].metric("Batches", f"{r['num_batches']}", border=True, help=f"batch IDs 1 to {r['num_batches']}")
    c[3].metric("Average batch size", f"{float(r['avg_batch_size']):,.2f}", border=True,
                help="records processed / number of non-empty batches")
    c[4].metric("Records", f"{r['total_records']:,}", border=True,
                help=f"{r['valid_records']:,} valid, {r['malformed_records']:,} malformed (kept apart, not queried)")

    tabs = st.tabs([f"{qid} · {spec.QUERIES[qid]['name']}" for qid in spec.QUERY_IDS] + ["Batches", "Run metadata"])
    for tab, qid in zip(tabs[:3], spec.QUERY_IDS):
        with tab:
            e = d["execs"][qid]
            cols = (["rank"] if qid == "Q2" else []) + list(spec.QUERIES[qid]["columns"])
            df = pd.DataFrame(d["results"][qid])
            if df.empty:
                st.info("No rows.")
                continue
            df = df[cols]
            st.caption(spec.QUERIES[qid]["definition"])
            callout(run_insights(qid, df, r["valid_records"], d["results"]), COLOR[p])
            st.altair_chart(query_chart(qid, df, COLOR[p]), width="stretch")
            st.caption(f"pipeline **{p}** · run **{r['run_id']}** · batch_id **{e['batch_id']}** (covers batches "
                       f"1 to {e['batch_id']}) · batch size **{r['batch_size']:,}** · average batch size "
                       f"**{float(r['avg_batch_size']):,.2f}** · query time **{e['duration_seconds']:.1f} s** · "
                       f"executed at **{e['finished_at']:%Y-%m-%d %H:%M:%S}** · {e['result_rows']:,} rows")
            with st.expander(f"All {len(df):,} rows", expanded=qid == "Q2"):
                st.dataframe(df, width="stretch", hide_index=True, height=min(38 + 35 * len(df), 420))
    with tabs[3]:
        b = pd.DataFrame(d["batches"])
        if not b.empty:
            b["duration_seconds"] = b["duration_seconds"].astype(float)
            st.caption("Each batch is processed by the engine as it arrives; batch IDs run 1, 2, 3 ... in input order.")
            st.altair_chart(alt.Chart(b).mark_bar(color=COLOR[p], cornerRadiusEnd=2).encode(
                x=alt.X("batch_id:O", title="batch id"), y=alt.Y("duration_seconds:Q", title="ETL seconds"),
                tooltip=["batch_id", alt.Tooltip("batch_size:Q", format=","), alt.Tooltip("valid_records:Q", format=","),
                         "malformed_records", alt.Tooltip("duration_seconds:Q", format=".1f")],
            ).properties(height=220), width="stretch")
            st.dataframe(b[["batch_id", "batch_size", "valid_records", "malformed_records", "first_line_no",
                            "last_line_no", "duration_seconds"]], width="stretch", hide_index=True)
    with tabs[4]:
        st.table(pd.DataFrame(_metadata_rows(d), columns=["field", "value"]).set_index("field"))
        st.write(f"**{r['malformed_records']:,} malformed record(s)**: counted, stored with their raw text, and "
                 "left out of the queries.")
        if d["malformed"]:
            st.dataframe(pd.DataFrame(d["malformed"]), width="stretch", hide_index=True)


# ---------------------------------------------------------------------------- page: overview
def page_overview() -> None:
    prof = dataset_profile()
    files = prof.get("files", {})
    st.html('<div class="hero"><h1>LogETL</h1><p>One ETL and three queries over the NASA web server logs '
            '(July and August 1995), run by the engine you choose. Every engine must return exactly the '
            'same answer; we measure how fast each one gets there.</p>'
            + "".join(chip(p) for p in ORDER) + "</div>")

    runs = runs_df()
    ok_runs = runs[(runs.status == "SUCCESS") & (runs.total_records == total_lines())] if not runs.empty else runs
    orc = oracle_summary()
    c = st.columns(5)
    c[0].metric("Log records", f"{total_lines():,}", border=True)
    c[1].metric("Raw files", f"{len(files) or 2} × .gz", border=True,
                help=" · ".join(f"{k}: {v['records']:,} lines" for k, v in files.items()))
    c[2].metric("Malformed records", f"{int(ok_runs.malformed_records.iloc[0]):,}" if len(ok_runs) else "-", border=True,
                help="Counted and stored, never dropped silently")
    c[3].metric("Full-data runs stored", f"{len(ok_runs)}", border=True)
    c[4].metric("Equal to the oracle", f"{orc[0]} / {orc[0]}" if orc and orc[1] else "-", border=True)

    st.subheader("How one run works")
    st.html(flow_html(
        ["Two official <code>.gz</code> files, read byte for byte",
         "Cuts the lines into batches with IDs 1, 2, 3 ... &nbsp;No parsing here",
         "Parse, clean, count, rank: <b>all inside the engine</b><br>" + "".join(chip(p) for p in ORDER),
         "Runs, batches, Q1/Q2/Q3 rows and their metadata",
         "Reports and comparisons (this app)"],
        PG, ["NASA logs", "Batcher (Python)", "Engine: choose one", "PostgreSQL", "Reporting UI"], "arch"))
    st.html('<div class="note">Python only moves raw lines in and result rows out. The timer runs from the first '
            'input read to the final PostgreSQL commit.</div>')

    with st.expander("One grammar, embedded verbatim in all four engines"):
        sample = first_raw_line()
        st.code(spec.LINE_REGEX, language="text")
        st.caption("A line is valid only if the whole line matches; otherwise it is malformed: counted, stored "
                   "with its raw text and left out of the queries. The same pattern sits in the Pig, Java, HiveQL "
                   "and MongoDB code; tests/test_spec_consistency.py fails if any copy differs.")
        if sample:
            import re
            m = re.fullmatch(spec.python_regex(spec.LINE_REGEX), sample, re.ASCII)
            rq = re.fullmatch(spec.python_regex(spec.REQUEST_REGEX), m.group(7), re.ASCII) if m else None
            st.markdown("**Example:** the first line of the July file, split the way every engine splits it "
                        "(shown here for illustration):")
            st.code(sample, language="text")
            if m and rq:
                st.dataframe(pd.DataFrame([{
                    "host": m.group(1), "log_date": f"{m.group(4)}-{spec.MONTHS.index(m.group(3)) + 1:02d}-{m.group(2)}",
                    "log_hour": int(m.group(5)), "http_method": rq.group(1), "resource_path": rq.group(2),
                    "protocol_version": rq.group(3), "status_code": int(m.group(8)),
                    "bytes_transferred": int(m.group(9)) if m.group(9) and m.group(9) != "-" else 0}]),
                    width="stretch", hide_index=True)
        bad = dataset_profile().get("malformed_examples", [])
        if bad:
            st.markdown(f"**The malformed record:** line {bad[0]['line_no_in_file']:,} of {bad[0]['file']} is just "
                        f"`{bad[0]['text']}` (the file ends mid-line). It is counted and stored, not dropped.")

    st.subheader("The three questions every engine answers")
    c = st.columns(3)
    for col, qid in zip(c, spec.QUERY_IDS):
        with col.container(border=True):
            st.markdown(f"**{qid} · {spec.QUERIES[qid]['name']}**")
            st.caption(spec.QUERIES[qid]["definition"])

    st.subheader("Four engines, one contract")
    fit = batch_cost_fit()
    summ = experiment_summary()
    c = st.columns(4)
    for col, p in zip(c, ORDER):
        with col.container(border=True):
            st.html(chip(p))
            st.markdown(f"**{ENGINE[p]['one_line']}**")
            st.caption(ENGINE[p]["model"])
            if not summ.empty and p in set(summ.pipeline):
                big = summ[summ.pipeline == p].sort_values("batch_size").iloc[-1]
                st.markdown(f"{big.runtime:,.0f} s at batch size {int(big.batch_size):,}")
            if p in fit:
                st.markdown(f"+{fit[p][1]:.1f} s for every extra batch")
            st.caption(f"{code_lines(p)} lines of pipeline code")


# ---------------------------------------------------------------------------- page: run
STAGES = ["Prepare", "ETL batches", "Q1", "Q2", "Q3", "Stored in PostgreSQL"]


def stages_html(done: int, active: int | None, label: str = "") -> str:
    out = []
    for i, s in enumerate(STAGES):
        cls = "done" if i < done else ("active" if i == active else "")
        txt = label if (i == active and label) else s
        out.append(f'<div class="{cls}">{"✓ " if cls == "done" else ""}{esc(txt)}</div>')
    return '<div class="stages">' + "".join(out) + "</div>"


def page_run() -> None:
    st.header("Run the ETL")
    left, right = st.columns([1.05, 1], gap="large")
    with left:
        pipeline = st.radio("1 · Choose exactly one execution pipeline", ORDER, horizontal=True,
                            format_func=SHORT.get, index=ORDER.index(st.query_params.get("engine", "mongodb"))
                            if st.query_params.get("engine") in ORDER else 3)
        st.html(f'<div class="note" style="margin:-6px 0 10px">{esc(ENGINE[pipeline]["model"])}</div>')
        preset = st.segmented_control("2 · Batch size (records per batch)", [100_000, 250_000, 500_000, 1_000_000],
                                      format_func=lambda b: f"{b:,}", default=1_000_000)
        with st.expander("Other batch size"):
            custom = int(st.number_input("Batch size", min_value=0, value=0, step=50_000,
                                         help="0 = use the size chosen above"))
        batch_size = custom or preset or 1_000_000
        go = st.button(f"Run {SHORT[pipeline]} with batch size {batch_size:,}", type="primary", icon=":material/play_arrow:",
                       key="run_button")
    n_lines = total_lines()
    k = math.ceil(n_lines / batch_size)
    with right, st.container(border=True):
        st.markdown("**What will happen**")
        c = st.columns(3)
        c[0].metric("Batches", k)
        c[1].metric("Average batch size", f"{n_lines / k:,.0f}")
        prev = stored_runtime(pipeline, batch_size)
        fit = batch_cost_fit().get(pipeline)
        if prev:
            c[2].metric("Expected", f"{prev[0] / 60:.1f} min", help=f"mean runtime of {prev[1]} stored run(s)")
        elif fit:
            c[2].metric("Expected", f"{(fit[0] + fit[1] * k) / 60:.1f} min",
                        help="estimate: fixed cost + cost per batch, fitted to the stored runs")
        st.html(vsteps_html(ENGINE[pipeline]["flow"], COLOR[pipeline]))
        st.caption("Stay on this page while it runs (leaving stops the run). To show other pages meanwhile, "
                   "open them in a second browser tab.")
    if not go:
        return

    cmd = [sys.executable, "-m", "logetl", "run", "--pipeline", pipeline, "--batch-size", str(batch_size),
           "--snapshot-every", "0"]
    st.divider()
    stage_box = st.empty()
    stage_box.html(stages_html(0, 0, "Preparing engine (not timed)"))
    m = st.columns(4)
    m_elapsed, m_batch, m_records, m_mal = (col.empty() for col in m)
    chart_box = st.empty()
    with st.expander("Engine log", expanded=False):
        log_box = st.empty()
    lines: list[str] = []
    batches: list[dict] = []
    queries: list[dict] = []
    run_id, status, final = None, None, {}
    t_start = time.time()

    def refresh_metrics(records: int = 0, malformed: int = 0) -> None:
        m_elapsed.metric("Elapsed", f"{time.time() - t_start:,.0f} s")
        m_batch.metric("Batches done", f"{len(batches)} / {k}")
        m_records.metric("Records processed", f"{records:,}")
        m_mal.metric("Malformed found", f"{malformed:,}")

    def refresh_chart() -> None:
        rows = [{"step": f"batch {b['batch_id']}", "phase": "ETL batch", "seconds": b["seconds"]} for b in batches]
        rows += [{"step": x["query_id"], "phase": "query", "seconds": x["seconds"]} for x in queries]
        if not rows:
            return
        order = [r["step"] for r in rows]
        chart_box.altair_chart(alt.Chart(pd.DataFrame(rows)).mark_bar(cornerRadiusEnd=2).encode(
            x=alt.X("step:N", sort=order, title=None, axis=alt.Axis(labelAngle=0)),
            y=alt.Y("seconds:Q", title="seconds"),
            color=alt.Color("phase:N", scale=alt.Scale(domain=["ETL batch", "query"], range=[COLOR[pipeline], PG]),
                            legend=alt.Legend(orient="top", title=None)),
            tooltip=["step", alt.Tooltip("seconds:Q", format=".1f")]).properties(height=220), width="stretch")

    refresh_metrics()
    records = malformed = 0
    proc = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, bufsize=1)
    try:
        for line in proc.stdout:
            line = line.rstrip("\n")
            if line.startswith("@@PROGRESS "):
                ev = json.loads(line[len("@@PROGRESS "):])
                e = ev["event"]
                if e == "run_started":
                    run_id = ev["run_id"]
                elif e == "batch_done":
                    batches.append(ev)
                    records, malformed = ev["records_so_far"], malformed + ev["malformed"]
                    nxt = f"Batch {len(batches) + 1} of {k}" if len(batches) < k else "Running Q1"
                    stage_box.html(stages_html(1, 1 if len(batches) < k else 2, nxt))
                    refresh_chart()
                elif e == "query_done":
                    queries.append(ev)
                    i = spec.QUERY_IDS.index(ev["query_id"])
                    stage_box.html(stages_html(2 + i + 1, 2 + i + 1))
                    refresh_chart()
                elif e == "run_finished":
                    status, final = ev["status"], ev
                refresh_metrics(records, malformed)
                continue
            if line.startswith("t0:") or "t0: reading input" in line:
                stage_box.html(stages_html(1, 1, f"Batch 1 of {k}"))
            lines.append(line)
            log_box.code("\n".join(lines[-30:]), language="text")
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
    if status != "SUCCESS" or not run_id:
        st.error(f"The run failed (exit code {proc.returncode}). The last lines of the engine log:")
        st.code("\n".join(lines[-12:]) or "(no output)", language="text")
        return

    stage_box.html(stages_html(len(STAGES), None))
    runs_df.clear()
    experiment_runs.clear()
    experiment_summary.clear()
    st.success(f"Run {run_id} finished in {final['runtime']:,.1f} s. Everything below is read back from PostgreSQL.",
               icon=":material/check_circle:")
    left, right = st.columns([1, 1.2], gap="large")
    with left:
        st.markdown("**Stored in PostgreSQL for this run**")
        counts = q("""SELECT 'etl_run' AS "table", count(*) AS "rows" FROM etl_run WHERE run_id=%(r)s
                      UNION ALL SELECT 'etl_batch', count(*) FROM etl_batch WHERE run_id=%(r)s
                      UNION ALL SELECT 'query_execution', count(*) FROM query_execution WHERE run_id=%(r)s
                      UNION ALL SELECT 'q1_daily_traffic', count(*) FROM q1_daily_traffic WHERE run_id=%(r)s
                      UNION ALL SELECT 'q2_top_resources', count(*) FROM q2_top_resources WHERE run_id=%(r)s
                      UNION ALL SELECT 'q3_hourly_errors', count(*) FROM q3_hourly_errors WHERE run_id=%(r)s
                      UNION ALL SELECT 'malformed_record', count(*) FROM malformed_record WHERE run_id=%(r)s""",
                   {"r": run_id})
        st.dataframe(pd.DataFrame(counts), width="stretch", hide_index=True)
        st.code(f"psql \"$LOGETL_PG_DSN\" -c \"SELECT * FROM v_final_q2 WHERE run_id = {run_id} ORDER BY rank;\"", language="bash")
    with right:
        st.markdown("**How this run compares with the stored runs**")
        same = q("SELECT pipeline, avg(runtime_seconds)::float AS mean_s, count(*) AS runs FROM etl_run "
                 "WHERE status='SUCCESS' AND label <> 'selftest' AND batch_size=%s AND total_records=%s "
                 "AND run_id <> %s GROUP BY pipeline", (batch_size, n_lines, run_id))
        if same:
            cmp = pd.DataFrame(same)
            cmp = pd.concat([cmp, pd.DataFrame([{"pipeline": pipeline, "mean_s": final["runtime"], "runs": 1}])])
            cmp["engine"] = [SHORT[x] + (" (this run)" if i == len(cmp) - 1 else "") for i, x in enumerate(cmp.pipeline)]
            cmp["color"] = cmp.pipeline.map(COLOR)
            st.altair_chart(alt.Chart(cmp).mark_bar(cornerRadiusEnd=3).encode(
                y=alt.Y("engine:N", sort="x", title=None), x=alt.X("mean_s:Q", title=f"seconds at batch size {batch_size:,}"),
                color=alt.Color("color:N", scale=None),
                opacity=alt.condition(alt.datum.engine == cmp.engine.iloc[-1], alt.value(1), alt.value(0.45)),
                tooltip=["engine", alt.Tooltip("mean_s:Q", format=",.1f", title="seconds"), "runs"],
            ).properties(height=190), width="stretch")
        else:
            st.caption("No other stored runs with this batch size yet.")
    st.divider()
    show_report(run_id)


# ---------------------------------------------------------------------------- page: results
def page_results() -> None:
    st.header("Results of a stored run")
    runs = runs_df()
    if runs.empty or not (runs.status == "SUCCESS").any():
        st.info("No finished runs yet. Start one on the Run page.")
        return
    runs = runs[runs.status == "SUCCESS"]
    c = st.columns([1.3, 2])
    with c[0]:
        pick = st.pills("Engine", ORDER, format_func=SHORT.get, selection_mode="multi", default=list(ORDER))
    shown = runs[runs.pipeline.isin(pick or ORDER)]
    if shown.empty:
        st.info("No runs for this selection.")
        return
    labels = {int(r.run_id): f"Run {r.run_id} · {SHORT[r.pipeline]} · batch size {r.batch_size:,} · "
                             f"{float(r.runtime_seconds):,.0f} s · {r.started_at:%Y-%m-%d %H:%M}"
              for r in shown.itertuples()}
    ids = list(labels)
    wanted = st.query_params.get("run")
    index = ids.index(int(wanted)) if wanted and wanted.isdecimal() and int(wanted) in ids else 0
    with c[1]:
        run_id = st.selectbox("Run", ids, index=index, format_func=labels.get)
    show_report(run_id)


# ---------------------------------------------------------------------------- page: engines
def page_engines() -> None:
    st.header("Inside the engines")
    wanted = st.query_params.get("engine")
    p = st.radio("Engine", ORDER, horizontal=True, format_func=SHORT.get,
                 index=ORDER.index(wanted) if wanted in ORDER else 0, label_visibility="collapsed")
    e = ENGINE[p]
    st.html(f'<div class="eng-head" style="background:{COLOR[p]}"><h2>{SHORT[p]}</h2><p>{esc(e["model"])}</p></div>')
    st.markdown("**The same batch, through this engine**")
    st.html(flow_html(e["flow"], COLOR[p]))

    left, right = st.columns([1.15, 1], gap="large")
    with left:
        st.markdown("**What is special here**")
        for s in e["special"]:
            st.markdown(f"- {s}")
        st.markdown(f":green[**Strength.**] {e['fast']}")
        st.markdown(f":red[**Cost.**] {e['slow']}")
    with right:
        st.markdown("**Measured on this machine**")
        summ = experiment_summary()
        d = summ[summ.pipeline == p].sort_values("batch_size", ascending=False) if not summ.empty else summ
        fit = batch_cost_fit().get(p)
        c = st.columns(3)
        if fit:
            c[0].metric("Fixed cost", f"{fit[0]:,.0f} s", border=True, help="runtime = fixed + per batch × batches "
                        "(least-squares fit over the batch sizes measured)")
            c[1].metric("Per extra batch", f"{fit[1]:,.1f} s", border=True)
        c[2].metric("Code lines", f"{code_lines(p)}", border=True)
        if not d.empty:
            t = pd.DataFrame({"batch size": d.batch_size.map(lambda b: f"{b:,}"), "batches": d.batches,
                              "runtime (s)": d.runtime.round(1), "ETL (s)": d.etl_s.round(1),
                              "Q1+Q2+Q3 (s)": d.queries_s.round(1), "runs": d.runs})
            st.dataframe(t, width="stretch", hide_index=True)

    st.markdown("**The real code** (read from `pipelines/`, exactly what the engine runs)")
    tabs = st.tabs(["ETL of one batch", "Q2 · Top resources"])
    for tab, key in zip(tabs, ("etl", "q2")):
        rel, lang = e[key]
        with tab:
            st.caption(f"pipelines/{rel}")
            st.code((ROOT / "pipelines" / rel).read_text(encoding="utf-8"), language=lang, height=420,
                    line_numbers=True)


# ---------------------------------------------------------------------------- page: compare
def why_text(a: str, b: str, bs: int, summ: pd.DataFrame, fit: dict) -> str:
    ra = summ[(summ.pipeline == a) & (summ.batch_size == bs)].iloc[0]
    rb = summ[(summ.pipeline == b) & (summ.batch_size == bs)].iloc[0]
    fast, slow = (a, b) if ra.runtime <= rb.runtime else (b, a)
    rf, rs = (ra, rb) if fast == a else (rb, ra)
    parts = [f'At batch size <b>{bs:,}</b> ({int(rf.batches)} batches), <b class="win">{SHORT[fast]}</b> finishes in '
             f"<b>{rf.runtime:,.0f} s</b> and {SHORT[slow]} in <b>{rs.runtime:,.0f} s</b>, "
             f"<b>{rs.runtime / rf.runtime:.1f}×</b> as long."]
    d_etl, d_q = rs.etl_s - rf.etl_s, rs.queries_s - rf.queries_s
    if abs(d_etl) >= abs(d_q):
        parts.append(f"Most of the gap is in the ETL of the batches ({rs.etl_s:,.0f} s vs {rf.etl_s:,.0f} s), "
                     f"not in the queries ({rs.queries_s:,.0f} s vs {rf.queries_s:,.0f} s).")
    else:
        parts.append(f"Most of the gap is in the three queries ({rs.queries_s:,.0f} s vs {rf.queries_s:,.0f} s); "
                     f"the ETL is closer ({rs.etl_s:,.0f} s vs {rf.etl_s:,.0f} s).")
    if a in fit and b in fit:
        parts.append(f"Each extra batch costs {SHORT[a]} <b>{fit[a][1]:.1f} s</b> and {SHORT[b]} "
                     f"<b>{fit[b][1]:.1f} s</b>, so smaller batches widen the gap for the engine with the larger number.")
        sizes = sorted(set(summ.batch_size))
        small = summ[summ.batch_size == sizes[0]].set_index("pipeline")
        large = summ[summ.batch_size == sizes[-1]].set_index("pipeline")
        if a in small.index and b in small.index and a in large.index and b in large.index:
            parts.append(f"From {sizes[-1]:,} down to {sizes[0]:,} records per batch, {SHORT[a]} grows "
                         f"{small.loc[a].runtime / large.loc[a].runtime:.1f}× and {SHORT[b]} "
                         f"{small.loc[b].runtime / large.loc[b].runtime:.1f}×.")
    return " ".join(parts)


def page_compare() -> None:
    st.header("Compare the engines")
    summ = experiment_summary()
    if summ.empty:
        st.info("No experiment runs stored yet: start one on the Run page, or run `bash scripts/run_experiments.sh`.")
        return
    fit = batch_cost_fit()
    sizes = sorted(set(summ.batch_size))

    # -- 1. runtime vs batch size
    st.subheader("1 · Runtime as the batches get smaller")
    base = alt.Chart(summ).encode(
        x=alt.X("batch_size:O", title="batch size (records)  →  fewer, larger batches",
                sort=sizes, axis=alt.Axis(labelExpr="datum.value >= 1000000 ? (datum.value/1000000)+'M' : "
                                                    "(datum.value/1000)+'k'", labelAngle=0)),
        color=alt.Color("engine:N", scale=pscale(), legend=alt.Legend(orient="top", title=None)))
    band = base.mark_rule(strokeWidth=2, opacity=.5).encode(y="runtime_min:Q", y2="runtime_max:Q")
    line = base.mark_line(strokeWidth=2.5).encode(y=alt.Y("runtime:Q", title="runtime (s), mean of the runs"))
    pts = base.mark_point(size=90, filled=True).encode(
        y="runtime:Q", shape=alt.Shape("engine:N", scale=alt.Scale(domain=[SHORT[p] for p in ORDER],
                                                                    range=[SHAPE[p] for p in ORDER]), legend=None),
        tooltip=["engine", alt.Tooltip("batch_size:Q", format=","), "batches", "runs",
                 alt.Tooltip("runtime:Q", format=",.1f"), alt.Tooltip("runtime_min:Q", format=",.1f"),
                 alt.Tooltip("runtime_max:Q", format=",.1f")])
    c = st.columns([2.2, 1], gap="large")
    with c[0]:
        st.altair_chart((band + line + pts).properties(height=330), width="stretch")
    with c[1]:
        big, small = sizes[-1], sizes[0]
        rb = summ[summ.batch_size == big].sort_values("runtime")
        rs = summ[summ.batch_size == small].sort_values("runtime")
        flat = min(fit, key=lambda p: fit[p][1]) if fit else None
        steep = max(fit, key=lambda p: fit[p][1]) if fit else None
        callout(f"With <b>{big:,}</b> records per batch the fastest is <b>{rb.iloc[0].engine}</b> "
                f"({rb.iloc[0].runtime:,.0f} s), the slowest <b>{rb.iloc[-1].engine}</b> ({rb.iloc[-1].runtime:,.0f} s).")
        if small != big:
            callout(f"With <b>{small:,}</b> the fastest is <b>{rs.iloc[0].engine}</b> "
                    f"({rs.iloc[0].runtime:,.0f} s), the slowest <b>{rs.iloc[-1].engine}</b> ({rs.iloc[-1].runtime:,.0f} s).")
        if flat == "mongodb" and steep != flat:
            callout(f"Why: every batch costs <b>{SHORT[steep]}</b> {fit[steep][1]:.1f} s extra (a new job each time), "
                    f"<b>{SHORT[flat]}</b> only {fit[flat][1]:.1f} s (the server is already running).", COLOR[flat])
        st.caption("Lines show the mean; the faint bar is the min to max of the repeated runs.")

    # -- 2. head to head
    st.subheader("2 · Two engines head to head")
    c = st.columns([1, 1, 1.2])
    a = c[0].selectbox("Engine A", ORDER, index=ORDER.index("hive"), format_func=SHORT.get)
    b = c[1].selectbox("Engine B", [p for p in ORDER if p != a],
                       index=[p for p in ORDER if p != a].index("mongodb") if a != "mongodb" else 0,
                       format_func=SHORT.get)
    bs = c[2].segmented_control("At batch size", sizes, format_func=lambda v: f"{v:,}", default=sizes[-1]) or sizes[-1]
    have = set(summ[summ.batch_size == bs].pipeline)
    if not {a, b} <= have:
        st.info("This pair was not measured at this batch size.")
    else:
        st.html(f'<div class="verdict">{why_text(a, b, bs, summ, fit)}</div>')
        ra = summ[(summ.pipeline == a) & (summ.batch_size == bs)].iloc[0]
        rb_ = summ[(summ.pipeline == b) & (summ.batch_size == bs)].iloc[0]
        metrics = [("Total runtime", "runtime", "s"), ("ETL of all batches", "etl_s", "s"),
                   ("ETL per batch", "per_batch_s", "s"), ("Q1 daily traffic", "q1", "s"),
                   ("Q2 top resources", "q2", "s"), ("Q3 hourly errors", "q3", "s")]
        rows = []
        for name, col, unit in metrics:
            va, vb = float(ra[col]), float(rb_[col])
            rows.append({"measure": name, SHORT[a]: f"{va:,.1f} {unit}", SHORT[b]: f"{vb:,.1f} {unit}",
                         "faster": SHORT[a] if va < vb else SHORT[b], "ratio": f"{max(va, vb) / min(va, vb):.1f}×"})
        rows.append({"measure": "Cost of one extra batch (fit)", SHORT[a]: f"{fit[a][1]:.1f} s" if a in fit else "-",
                     SHORT[b]: f"{fit[b][1]:.1f} s" if b in fit else "-",
                     "faster": (SHORT[a] if fit[a][1] < fit[b][1] else SHORT[b]) if a in fit and b in fit else "-",
                     "ratio": f"{max(fit[a][1], fit[b][1]) / min(fit[a][1], fit[b][1]):.0f}×"
                     if a in fit and b in fit else "-"})
        rows.append({"measure": "Pipeline code (lines)", SHORT[a]: f"{code_lines(a)}", SHORT[b]: f"{code_lines(b)}",
                     "faster": "-", "ratio": f"{max(code_lines(a), code_lines(b)) / min(code_lines(a), code_lines(b)):.1f}×"})
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)
        c = st.columns(2, gap="large")
        for col, p in zip(c, (a, b)):
            with col.container(border=True):
                st.html(chip(p) + f'<span style="color:#64748b;font-size:.9rem">{esc(ENGINE[p]["model"])}</span>')
                st.markdown(f":green[**Wins because.**] {ENGINE[p]['fast']}")
                st.markdown(f":red[**Pays for.**] {ENGINE[p]['slow']}")

    # -- 3. where the time goes
    st.subheader("3 · Where the time goes")
    bs3 = st.segmented_control("Batch size", sizes, format_func=lambda v: f"{v:,}", default=sizes[-1],
                               key="bs3") or sizes[-1]
    d = summ[summ.batch_size == bs3]
    long = pd.concat([d.assign(phase=ph, seconds=d[col]) for ph, col in
                      (("ETL of all batches", "etl_s"), ("Q1 + Q2 + Q3", "queries_s"), ("other (load, commit)", "other_s"))])
    st.altair_chart(alt.Chart(long).mark_bar().encode(
        y=alt.Y("engine:N", sort=[SHORT[p] for p in ORDER], title=None),
        x=alt.X("seconds:Q", title=f"seconds at batch size {bs3:,}", stack="zero"),
        color=alt.Color("phase:N", scale=alt.Scale(domain=["ETL of all batches", "Q1 + Q2 + Q3", "other (load, commit)"],
                                                   range=["#7C5CC4", "#f59e0b", "#94a3b8"]),
                        legend=alt.Legend(orient="top", title=None)),
        order=alt.Order("phase_order:Q"),
        tooltip=["engine", "phase", alt.Tooltip("seconds:Q", format=",.1f")],
    ).transform_calculate(phase_order="datum.phase == 'ETL of all batches' ? 0 : datum.phase == 'Q1 + Q2 + Q3' ? 1 : 2")
                    .properties(height=60 * len(d) + 40), width="stretch")
    qmin = d.loc[d.q1.idxmin()]
    hadoop = d[d.pipeline != "mongodb"]
    if qmin.pipeline == "mongodb" and not hadoop.empty:
        callout(f"Queries: <b>{qmin.engine}</b> answers Q1 in {qmin.q1:.1f} s and Q3 in {qmin.q3:.1f} s, because it "
                f"aggregates in a running server. The Hadoop engines start MapReduce jobs for every query "
                f"({hadoop.q1.min():.0f} s or more for Q1). Q2 is the heaviest query "
                f"everywhere: counting distinct hosts per path needs a second grouping.")

    # -- 4. same answer
    st.subheader("4 · Same answer from every engine")
    with db() as s:
        latest = s.latest_successful_by_pipeline(bs3)
        ids = [latest[p] for p in ORDER if p in latest]
        if len(ids) >= 2:
            from logetl.verify import compare, fingerprint
            ok, table = compare([fingerprint(s, i) for i in ids])
            df = pd.DataFrame(table, columns=["pipeline", "run", "batch_size", "accounting", "batches", "Q1", "Q2", "Q3"])
            df["batch_size"] = df["batch_size"].map("{:,}".format)
            (st.success if ok else st.error)(
                f"The latest {len(ids)} runs at batch size {bs3:,} return identical record counts, batches and "
                f"Q1/Q2/Q3 rows." if ok else "Mismatch found between engines.",
                icon=":material/verified:" if ok else ":material/error:")
            st.dataframe(df, width="stretch", hide_index=True)
    orc = oracle_summary()
    if orc:
        st.caption(f"Also checked offline: all {orc[0]} stored full-data runs equal an independent Python oracle "
                   "computed from the raw files (`./logetl.sh verify --oracle`, results/sample_outputs/verify_all_runs.txt).")


# ---------------------------------------------------------------------------- page: system
@st.cache_data(ttl=15)
def service_status() -> list[tuple[str, bool, str]]:
    def port(host: str, p: int) -> bool:
        try:
            with socket.create_connection((host, p), timeout=0.6):
                return True
        except OSError:
            return False
    out = []
    try:
        with db():
            pass
        out.append(("PostgreSQL", True, "results and run metadata"))
    except Exception as e:  # noqa: BLE001
        out.append(("PostgreSQL", False, str(e)[:100]))
    mongo = urlparse(CFG.mongo_uri)
    out.append(("MongoDB", port(mongo.hostname or "127.0.0.1", mongo.port or 27017), "mongod"))
    out.append(("HDFS", port("127.0.0.1", 9870), "NameNode web UI :9870"))
    out.append(("YARN", port("127.0.0.1", 8088), "ResourceManager :8088"))
    return out


def page_system() -> None:
    st.header("System")
    for name, up, detail in service_status():
        st.html(f'<div style="margin:4px 0"><span class="dot" style="color:{"#22c55e" if up else "#ef4444"}">●</span>'
                f'<b>{name}</b> · {"up" if up else "down"} <span style="color:#64748b">({esc(detail)})</span></div>')
    st.caption("Start everything with `bash setup/start_services.sh` inside Ubuntu (WSL).")
    if st.button("Check the four engines (takes about a minute)"):
        from logetl.engines import get_engine
        from logetl.shell import RunLog
        rows = []
        with st.spinner("Asking each engine ..."):
            for p in ORDER:
                try:
                    eng = get_engine(p, CFG, RunLog(None, echo=False))
                    eng.check_ready()
                    rows.append((SHORT[p], "READY", eng.describe()))
                    eng.close()
                except Exception as e:  # noqa: BLE001
                    rows.append((SHORT[p], "NOT READY", str(e)[:160]))
        st.dataframe(pd.DataFrame(rows, columns=["engine", "state", "details"]), width="stretch", hide_index=True)


# ---------------------------------------------------------------------------- navigation
PAGES = {"Overview": page_overview, "Run": page_run, "Results": page_results, "Engines": page_engines,
         "Compare": page_compare, "System": page_system}
ICONS = {"Overview": ":material/home:", "Run": ":material/play_circle:", "Results": ":material/table_chart:",
         "Engines": ":material/settings:", "Compare": ":material/compare_arrows:", "System": ":material/dns:"}
with st.sidebar:
    st.markdown("## LogETL")
    st.caption("NASA HTTP logs · July and August 1995  \nPig · MapReduce · Hive · MongoDB → PostgreSQL")
    start = st.query_params.get("page", "Overview")          # deep link, e.g. ?page=Engines&engine=hive
    page = st.radio("Page", list(PAGES), index=list(PAGES).index(start) if start in PAGES else 0,
                    format_func=lambda n: f"{ICONS[n]} {n}", label_visibility="collapsed")
    st.divider()
    try:
        st.html("".join(f'<div style="font-size:.85rem;margin:2px 0"><span class="dot" style="color:'
                        f'{"#22c55e" if up else "#ef4444"}">●</span>{name}</div>' for name, up, _ in service_status()))
    except Exception:  # noqa: BLE001
        pass
try:
    PAGES[page]()
except psycopg.OperationalError as e:
    st.error(f"PostgreSQL is not reachable: {str(e).strip()[:300]}", icon=":material/database_off:")
    st.markdown("Start it in the Ubuntu terminal, then reload this page. If the database does not exist yet, run "
                "the second command once.")
    st.code("sudo service postgresql start\nsudo bash setup/setup_postgres.sh", language="bash")
