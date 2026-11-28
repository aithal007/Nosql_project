"""Reporting module: reads the stored results + execution metadata of one run
from PostgreSQL and renders them (terminal text or a self-contained HTML page).

Rendering is a separate step from the ETL run, so it is never included in the
run's runtime (as required by the project statement).
"""
from __future__ import annotations

import base64
import html
import io
from datetime import datetime
from pathlib import Path

from tabulate import tabulate

from logetl import spec
from logetl.db import Store


class ReportError(RuntimeError):
    pass


# ---------------------------------------------------------------------- data
def load_report(store: Store, run_id: int, watermark: int | None = None) -> dict:
    run = store.get_run(run_id)
    if not run:
        raise ReportError(f"run {run_id} not found")
    if run["status"] != "SUCCESS":
        raise ReportError(f"run {run_id} has status {run['status']}: {run.get('error_message') or ''}")
    wm = watermark or run["num_batches"]
    execs = [e for e in store.get_query_execs(run_id) if e["batch_id"] == wm]
    if not execs:
        raise ReportError(f"run {run_id} has no results for batch_id={wm}")
    return {
        "run": run,
        "watermark": wm,
        "batches": store.get_batches(run_id),
        "execs": {e["query_id"]: e for e in execs},
        "results": {q: store.get_results(run_id, q, wm) for q in spec.QUERY_IDS},
        "malformed": store.get_malformed(run_id, limit=20),
    }


def _fmt_ts(ts) -> str:
    if ts is None:
        return "-"
    if isinstance(ts, datetime):
        return ts.astimezone().strftime("%Y-%m-%d %H:%M:%S %Z")
    return str(ts)


def _metadata_rows(d: dict) -> list[tuple[str, str]]:
    r = d["run"]
    first_last = f"{d['batches'][0]['batch_id']}..{d['batches'][-1]['batch_id']}" if d["batches"] else "-"
    return [
        ("Run identifier", f"{r['run_id']}  (r{r['run_id']:05d})"),
        ("Selected pipeline", f"{spec.PIPELINE_LABELS[r['pipeline']]}  [{r['pipeline']}]"),
        ("Engine", r["engine_info"] or "-"),
        ("Status", r["status"]),
        ("Input files", r["input_files"]),
        ("Started (t0: input read begins)", _fmt_ts(r["started_at"])),
        ("Finished (t1: final results committed)", _fmt_ts(r["finished_at"])),
        ("Runtime", f"{r['runtime_seconds']:.2f} s"),
        ("Configured batch size", f"{r['batch_size']:,} records"),
        ("Number of batches", f"{r['num_batches']}  (batch IDs {first_last})"),
        ("Average batch size", f"{float(r['avg_batch_size']):,.2f}  (= {r['total_records']:,} records / "
                               f"{r['num_batches']} non-empty batches)"),
        ("Records processed", f"{r['total_records']:,}  (valid {r['valid_records']:,} | "
                              f"malformed {r['malformed_records']:,})"),
        ("Results shown", f"batch_id = {d['watermark']} (cover batches 1..{d['watermark']})"),
        ("Host", r["host_info"] or "-"),
    ]


def _batch_rows(d: dict) -> list[list]:
    return [[b["batch_id"], f"{b['batch_size']:,}", f"{b['valid_records']:,}", b["malformed_records"],
             f"{b['first_line_no']:,}", f"{b['last_line_no']:,}", f"{b['duration_seconds']:.2f}"]
            for b in d["batches"]]


BATCH_HEADERS = ["batch_id", "batch_size", "valid", "malformed", "first_line", "last_line", "seconds"]


def _query_meta(d: dict, qid: str) -> list[tuple[str, str]]:
    r, e = d["run"], d["execs"][qid]
    return [("pipeline", r["pipeline"]), ("query", f"{qid} - {e['query_name']}"),
            ("run_id", str(r["run_id"])), ("batch_id", str(e["batch_id"])),
            ("batch_size", f"{r['batch_size']:,}"), ("avg_batch_size", f"{float(r['avg_batch_size']):,.2f}"),
            ("query runtime", f"{e['duration_seconds']:.2f} s"), ("run runtime", f"{r['runtime_seconds']:.2f} s"),
            ("rows", str(e["result_rows"])), ("executed_at", _fmt_ts(e["finished_at"]))]


def _result_table(qid: str, rows: list[dict]) -> tuple[list[str], list[list]]:
    cols = list(spec.QUERIES[qid]["columns"])
    if qid == "Q2":
        cols = ["rank"] + cols
    body = []
    for row in rows:
        vals = []
        for c in cols:
            v = row[c]
            if c == "error_rate":
                v = f"{v:.6f}"
            elif isinstance(v, int) and c not in ("status_code", "log_hour", "rank"):
                v = f"{v:,}"
            vals.append(v)
        body.append(vals)
    return cols, body


# ---------------------------------------------------------------------- text
def render_text(d: dict, all_rows: bool = False, max_rows: int = 30) -> str:
    out = []
    bar = "=" * 100
    out += [bar, f" LogETL REPORT  -  run {d['run']['run_id']}  -  {spec.PIPELINE_LABELS[d['run']['pipeline']]}", bar]
    out.append(tabulate(_metadata_rows(d), tablefmt="plain"))
    out += ["", "-" * 100, " BATCHES", "-" * 100]
    out.append(tabulate(_batch_rows(d), headers=BATCH_HEADERS, tablefmt="simple", disable_numparse=True))
    out += ["", "-" * 100, " QUERY EXECUTIONS", "-" * 100]
    ex_rows = [[q, e["query_name"], d["run"]["pipeline"], e["batch_id"], f"{d['run']['batch_size']:,}",
                f"{float(d['run']['avg_batch_size']):,.2f}", f"{e['duration_seconds']:.2f}", e["result_rows"]]
               for q, e in sorted(d["execs"].items())]
    out.append(tabulate(ex_rows, headers=["query", "name", "pipeline", "batch_id", "batch_size", "avg_batch_size",
                                          "runtime_s", "rows"], tablefmt="simple", disable_numparse=True))
    for qid in spec.QUERY_IDS:
        out += ["", "=" * 100, f" {qid}  {spec.QUERIES[qid]['name'].upper()}", "=" * 100]
        out.append("  " + "  |  ".join(f"{k}: {v}" for k, v in _query_meta(d, qid)))
        cols, body = _result_table(qid, d["results"][qid])
        shown = body if (all_rows or len(body) <= max_rows) else body[:max_rows]
        out.append(tabulate(shown, headers=cols, tablefmt="simple", disable_numparse=True))
        if len(shown) < len(body):
            out.append(f"  ... {len(body) - len(shown)} more rows (use --all, or the HTML report)")
    out += ["", "-" * 100, f" MALFORMED RECORDS: {d['run']['malformed_records']:,} (sample)", "-" * 100]
    for m in d["malformed"]:
        out.append(f"  batch {m['batch_id']}: {m['raw_line'][:150]!r}")
    return "\n".join(out)


# ---------------------------------------------------------------------- html
def _chart_png(fig) -> str:
    buf = io.BytesIO()
    fig.savefig(buf, format="png", dpi=110, bbox_inches="tight")
    return base64.b64encode(buf.getvalue()).decode()


def _charts(d: dict) -> dict[str, str]:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    charts = {}
    ink, muted, grid = "#1f2937", "#6b7280", "#e5e7eb"
    plt.rcParams.update({"font.size": 9, "axes.edgecolor": grid, "axes.labelcolor": muted,
                         "xtick.color": muted, "ytick.color": muted})
    # Q1: requests per day split by status class
    q1 = d["results"]["Q1"]
    days = sorted({r["log_date"] for r in q1})
    classes = [("2xx", "#2563eb", lambda s: 200 <= s < 300), ("3xx", "#0d9488", lambda s: 300 <= s < 400),
               ("4xx/5xx", "#dc2626", lambda s: s >= 400)]
    fig, ax = plt.subplots(figsize=(9, 2.8))
    bottom = [0] * len(days)
    for name, color, pred in classes:
        vals = [sum(r["request_count"] for r in q1 if r["log_date"] == day and pred(r["status_code"])) for day in days]
        ax.bar(range(len(days)), vals, bottom=bottom, color=color, label=name, width=0.8)
        bottom = [b + v for b, v in zip(bottom, vals)]
    ax.set_xticks(range(0, len(days), 3))
    ax.set_xticklabels([str(days[i])[5:] for i in range(0, len(days), 3)], rotation=0)
    ax.set_ylabel("requests / day")
    ax.legend(frameon=False, ncol=3, loc="upper left")
    ax.grid(axis="y", color=grid)
    ax.spines[["top", "right"]].set_visible(False)
    charts["Q1"] = _chart_png(fig)
    plt.close(fig)
    # Q2: top resources
    q2 = d["results"]["Q2"]
    fig, ax = plt.subplots(figsize=(9, 4.2))
    ax.barh([r["resource_path"][-48:] for r in q2][::-1], [r["request_count"] for r in q2][::-1], color="#2563eb")
    ax.set_xlabel("requests")
    ax.grid(axis="x", color=grid)
    ax.spines[["top", "right"]].set_visible(False)
    ax.tick_params(axis="y", labelcolor=ink)
    charts["Q2"] = _chart_png(fig)
    plt.close(fig)
    # Q3: hourly error rate
    q3 = d["results"]["Q3"]
    fig, ax = plt.subplots(figsize=(9, 2.6))
    ax.plot(range(len(q3)), [100 * r["error_rate"] for r in q3], color="#dc2626", linewidth=0.8)
    ax.set_ylabel("error rate (%)")
    ticks = [i for i, r in enumerate(q3) if r["log_hour"] == 0][::3]
    ax.set_xticks(ticks)
    ax.set_xticklabels([str(q3[i]["log_date"])[5:] for i in ticks])
    ax.grid(axis="y", color=grid)
    ax.spines[["top", "right"]].set_visible(False)
    charts["Q3"] = _chart_png(fig)
    plt.close(fig)
    return charts


def _html_table(headers, rows, cls="") -> str:
    th = "".join(f"<th>{html.escape(str(h))}</th>" for h in headers)
    trs = "".join("<tr>" + "".join(f"<td>{html.escape(str(v))}</td>" for v in r) + "</tr>" for r in rows)
    return f'<table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{trs}</tbody></table>'


def render_html(d: dict, with_charts: bool = True) -> str:
    r = d["run"]
    charts = _charts(d) if with_charts else {}
    meta = "".join(f"<tr><th>{html.escape(k)}</th><td>{html.escape(str(v))}</td></tr>" for k, v in _metadata_rows(d))
    sections = []
    for qid in spec.QUERY_IDS:
        cols, body = _result_table(qid, d["results"][qid])
        chips = "".join(f'<span class="chip"><b>{html.escape(k)}</b> {html.escape(v)}</span>'
                        for k, v in _query_meta(d, qid))
        img = f'<img alt="{qid} chart" src="data:image/png;base64,{charts[qid]}">' if qid in charts else ""
        sections.append(
            f'<section><h2>{qid} &middot; {html.escape(spec.QUERIES[qid]["name"])}</h2>'
            f'<p class="def">{html.escape(spec.QUERIES[qid]["definition"])}</p><div class="chips">{chips}</div>'
            f'{img}<div class="scroll">{_html_table(cols, body, "num")}</div></section>')
    malformed = "".join(f"<li>batch {m['batch_id']}: <code>{html.escape(m['raw_line'][:200])}</code></li>"
                        for m in d["malformed"]) or "<li>none</li>"
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LogETL run {r['run_id']} report</title>
<style>
:root{{--bg:#ffffff;--ink:#111827;--muted:#6b7280;--line:#e5e7eb;--accent:#2563eb;--soft:#f3f4f6}}
@media (prefers-color-scheme: dark){{:root{{--bg:#0f172a;--ink:#e5e7eb;--muted:#9ca3af;--line:#334155;--accent:#60a5fa;--soft:#1e293b}}}}
body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}}
main{{max-width:1100px;margin:0 auto;padding:24px 16px 64px}}
h1{{font-size:22px;margin:0 0 4px}} h2{{font-size:17px;margin:32px 0 6px}}
.sub{{color:var(--muted);margin:0 0 20px}} .def{{color:var(--muted);margin:0 0 8px}}
table{{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}}
th,td{{border-bottom:1px solid var(--line);padding:4px 8px;text-align:left;vertical-align:top}}
table.meta th{{width:260px;color:var(--muted);font-weight:500}}
table.num td{{white-space:nowrap}} thead th{{position:sticky;top:0;background:var(--soft)}}
.scroll{{max-height:420px;overflow:auto;border:1px solid var(--line);border-radius:6px}}
.chips{{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0 10px}}
.chip{{background:var(--soft);border-radius:999px;padding:2px 10px;font-size:12px}}
img{{max-width:100%;height:auto;background:#fff;border-radius:6px;margin:4px 0 8px}}
code{{font-size:12px}}
</style></head><body><main>
<h1>LogETL report &middot; run {r['run_id']} &middot; {html.escape(spec.PIPELINE_LABELS[r['pipeline']])}</h1>
<p class="sub">NASA HTTP logs (Jul + Aug 1995) &middot; generated {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}
from PostgreSQL</p>
<h2>Execution metadata</h2><table class="meta">{meta}</table>
<h2>Batches</h2><div class="scroll">{_html_table(BATCH_HEADERS, _batch_rows(d), "num")}</div>
{''.join(sections)}
<h2>Malformed records ({r['malformed_records']:,})</h2><ul>{malformed}</ul>
</main></body></html>"""


def write_html(d: dict, path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(render_html(d), encoding="utf-8")
    return path
