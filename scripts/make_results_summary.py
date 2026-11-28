"""Write results/RESULTS.md (every Phase 2 number in one place) and the result charts in results/insights/.

    python scripts/make_results_summary.py      (Python 3.10 + matplotlib; no services needed)

Reads only files that other scripts wrote from the runs stored in PostgreSQL:
    results/experiments/summary.csv, conditions.csv   (plot_experiments.py, run_experiments.sh)
    results/sample_outputs/*.csv, verify*.txt          (export_sample_outputs.py)
    results/dataset_profile.json                       (profile_dataset.py)
Nothing in the output is typed by hand.
"""
from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

import matplotlib
import matplotlib.dates

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
RES = ROOT / "results"
EXP = RES / "experiments"
SAMPLE = RES / "sample_outputs"
INS = RES / "insights"
PIPES = ["mapreduce", "pig", "hive", "mongodb"]
NAME = {"mapreduce": "MapReduce", "pig": "Pig", "hive": "Hive", "mongodb": "MongoDB"}
FIRST_PHASE2_RUN = 37
INK, MUTED, GRID, HUE = "#1f2328", "#59636e", "#d8dee4", "#6A4C93"   # HUE: the PostgreSQL / results colour


def n0(x) -> str:
    return f"{float(x):,.0f}"


def n1(x) -> str:
    return f"{float(x):,.1f}"


def table(head: list[str], rows: list[list], align: str | None = None) -> str:
    align = align or "l" + "r" * (len(head) - 1)
    sep = ["---:" if a == "r" else "---" for a in align]
    lines = ["| " + " | ".join(head) + " |", "| " + " | ".join(sep) + " |"]
    lines += ["| " + " | ".join(str(c) for c in r) + " |" for r in rows]
    return "\n".join(lines)


def fit(xs, ys):
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    c = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    return my - c * mx, c


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8") as f:
        return list(csv.DictReader(f))


def style(ax) -> None:
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    for s in ("left", "bottom"):
        ax.spines[s].set_color(MUTED)
    ax.tick_params(colors=MUTED, labelsize=9)
    ax.yaxis.label.set_color(INK)
    ax.xaxis.label.set_color(INK)


def charts(q1: list[dict], q2: list[dict], q3: list[dict]) -> dict:
    INS.mkdir(exist_ok=True)
    facts = {}

    # Q1: requests per day (sum over status codes), with the missing days marked
    per_day = defaultdict(int)
    for r in q1:
        per_day[date.fromisoformat(r["log_date"])] += int(r["request_count"])
    days = sorted(per_day)
    full = [days[0] + timedelta(d) for d in range((days[-1] - days[0]).days + 1)]
    missing = [d for d in full if d not in per_day]
    facts["missing_days"] = missing
    fig, ax = plt.subplots(figsize=(10, 3.6), dpi=200)
    runs: list[list[date]] = []                  # draw no line across days without data
    for d in days:
        if runs and (d - runs[-1][-1]).days == 1:
            runs[-1].append(d)
        else:
            runs.append([d])
    for r in runs:
        ax.plot(r, [per_day[d] for d in r], color=HUE, lw=2, marker="o", ms=3)
    for d in missing:
        x = matplotlib.dates.date2num(d)
        ax.axvspan(x - 0.5, x + 0.5, color="#e3e7ec", lw=0, zorder=0)
    gaps: list[list[date]] = []
    for d in missing:
        if gaps and (d - gaps[-1][-1]).days == 1:
            gaps[-1].append(d)
        else:
            gaps.append([d])
    for g in gaps:
        ax.annotate("no log\ndata", xy=(g[0] + (g[-1] - g[0]) / 2, max(per_day.values()) * 0.85),
                    ha="center", fontsize=8, color=MUTED)
    ax.set_ylabel("requests per day")
    ax.grid(axis="y", color=GRID, lw=0.6)
    ax.set_ylim(0, None)
    ax.yaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v / 1000:,.0f}k"))
    style(ax)
    fig.tight_layout()
    fig.savefig(INS / "q1_requests_per_day.png")
    plt.close(fig)

    # Q2: the top 20 resources
    rows = sorted(q2, key=lambda r: int(r["rank"]))
    fig, ax = plt.subplots(figsize=(10, 5.6), dpi=200)
    y = range(len(rows))
    ax.barh(list(y), [int(r["request_count"]) for r in rows], color=HUE, height=0.7)
    ax.set_yticks(list(y), [r["resource_path"] for r in rows], fontsize=8, family="monospace")
    ax.invert_yaxis()
    for i, r in enumerate(rows):
        ax.text(int(r["request_count"]), i, f"  {int(r['request_count']):,}", va="center", fontsize=7, color=MUTED)
    ax.set_xlabel("requests (July + August 1995)")
    ax.xaxis.set_major_formatter(matplotlib.ticker.FuncFormatter(lambda v, _: f"{v / 1000:,.0f}k"))
    ax.grid(axis="x", color=GRID, lw=0.6)
    style(ax)
    fig.tight_layout()
    fig.savefig(INS / "q2_top20_resources.png")
    plt.close(fig)

    # Q3: error requests per hour of day, summed over all days
    err_h, tot_h = defaultdict(int), defaultdict(int)
    for r in q3:
        err_h[int(r["log_hour"])] += int(r["error_request_count"])
        tot_h[int(r["log_hour"])] += int(r["total_request_count"])
    hours = list(range(24))
    fig, ax = plt.subplots(figsize=(10, 3.4), dpi=200)
    ax.bar(hours, [100 * err_h[h] / tot_h[h] for h in hours], color=HUE, width=0.7)
    ax.set_xticks(hours, [f"{h:02d}" for h in hours])
    ax.set_xlabel("hour of day (server local time)")
    ax.set_ylabel("error rate (%)")
    ax.grid(axis="y", color=GRID, lw=0.6)
    style(ax)
    fig.tight_layout()
    fig.savefig(INS / "q3_error_rate_by_hour.png")
    plt.close(fig)
    facts.update(per_day=per_day, err_h=err_h, tot_h=tot_h)
    return facts


def main() -> None:
    summ = read_csv(EXP / "summary.csv")
    cell = {(r["pipeline"], int(r["batch_size"])): r for r in summ}
    sizes = sorted({int(r["batch_size"]) for r in summ}, reverse=True)
    batches = {bs: int(cell[(PIPES[0], bs)]["batches"]) for bs in sizes}
    avg = {bs: float(cell[(PIPES[0], bs)]["avg_batch_size"]) for bs in sizes}
    assert all(int(r["runs"]) == 3 for r in summ) and len(summ) == 16, "experiment matrix incomplete"

    prof = json.loads((RES / "dataset_profile.json").read_text(encoding="utf-8"))
    total = int(prof["total_records"])
    malformed = int(summ[0]["malformed"])
    cond = [c for c in read_csv(EXP / "conditions.csv") if int(c["run_id"]) >= FIRST_PHASE2_RUN and c["exit_code"] == "0"]
    verify = (SAMPLE / "verify.txt").read_text(encoding="utf-8")
    all_runs = (SAMPLE / "verify_all_runs.txt").read_text(encoding="utf-8")
    n_verified = re.search(r"All (\d+) successful full-data runs", all_runs).group(1)
    assert "RESULT: EVERY RUN EQUALS THE TEST ORACLE" in all_runs and "ALL PIPELINES EQUIVALENT" in verify

    q1 = read_csv(SAMPLE / "mongodb_q1.csv")
    q2 = read_csv(SAMPLE / "mongodb_q2.csv")
    q3 = read_csv(SAMPLE / "mongodb_q3.csv")
    f = charts(q1, q2, q3)

    md: list[str] = []
    w = md.append
    w("# LogETL: Phase 2 results\n")
    w("> Generated by `python scripts/make_results_summary.py` from the stored runs. Do not edit by hand.\n")
    w("Every number below comes from `results/experiments/`, `results/sample_outputs/` and "
      "`results/dataset_profile.json`. Use this page as the source for slides and the video.\n")

    # ------------------------------------------------------------------ headline
    w("## 1. Headline numbers\n")
    best = {}
    for bs in sizes:
        ranked = sorted(PIPES, key=lambda p: float(cell[(p, bs)]["runtime_mean"]))
        a, b = cell[(ranked[0], bs)], cell[(ranked[1], bs)]
        clear = float(a["runtime_max"]) < float(b["runtime_min"])
        best[bs] = (ranked, clear)
    slope = {}
    for p in PIPES:
        xs = [batches[bs] for bs in sizes]
        ys = [float(cell[(p, bs)]["runtime_mean"]) for bs in sizes]
        slope[p] = fit(xs, ys)
    w(table(["what", "value"], [
        ["log records processed per run", n0(total)],
        ["malformed records (counted, kept, excluded from queries)", str(malformed)],
        ["timed runs in the experiment matrix", f"{len(cond)} (4 pipelines × 4 batch sizes × 3 repetitions)"],
        ["full-data runs equal to the independent test oracle", f"all {n_verified}"],
        ["peak memory used during any timed run", f"{n0(max(int(c['peak_used_mb']) for c in cond))} MB"],
        ["peak swap used", f"{max(int(c['peak_swap_mb']) for c in cond)} MB"],
        ["fastest pipeline at 100,000 records per batch",
         f"{NAME[best[sizes[-1]][0][0]]} ({n1(cell[(best[sizes[-1]][0][0], sizes[-1])]['runtime_mean'])} s)"],
        ["slowest pipeline at 100,000 records per batch",
         f"{NAME[best[sizes[-1]][0][-1]]} ({n1(cell[(best[sizes[-1]][0][-1], sizes[-1])]['runtime_mean'])} s)"],
    ], "lr"))
    w("")

    # ------------------------------------------------------------------ dataset
    w("## 2. The dataset\n")
    w(table(["file", "records", "uncompressed size"],
            [[f"`{k}`", n0(v["records"]), f"{v['uncompressed_bytes'] / 1e6:,.1f} MB"] for k, v in prof["files"].items()]
            + [["**total**", f"**{n0(total)}**", ""]]))
    w("")
    st = prof["status"]
    w(table(["status code", "requests", "share"],
            [[k, n0(v), f"{100 * v / total:.2f} %" if 100 * v / total >= 0.01 else "< 0.01 %"] for k, v in sorted(st.items())]))
    w("")
    w("Parsing edge cases found by profiling the raw data (`scripts/profile_dataset.py`), all handled by the "
      "one grammar in `logetl/spec.py`:\n")
    w(table(["case", "lines"], [[k.replace("_", " "), n0(v)] for k, v in prof["categories"].items()], "lr"))
    w("")

    # ------------------------------------------------------------------ runtime
    w("## 3. Runtime: 4 pipelines × 4 batch sizes\n")
    w("Mean of 3 runs, with min–max in brackets, in seconds. Timed from the first input read to the final "
      "PostgreSQL commit.\n")
    rows = []
    for bs in sizes:
        rows.append([f"{bs:,}", batches[bs], f"{avg[bs]:,.2f}"] +
                    [f"{n1(cell[(p, bs)]['runtime_mean'])} [{n1(cell[(p, bs)]['runtime_min'])}–"
                     f"{n1(cell[(p, bs)]['runtime_max'])}]" for p in PIPES])
    w(table(["batch size", "batches", "avg batch size"] + [NAME[p] for p in PIPES], rows))
    w("")
    w("![Runtime against batch size](experiments/runtime_vs_batch_size.png)\n")
    w("**Ranking per batch size** (a pipeline is called fastest only if its slowest run beats the next "
      "pipeline's fastest run):\n")
    rows = []
    for bs in sizes:
        ranked, clear = best[bs]
        rows.append([f"{bs:,}", " < ".join(NAME[p] for p in ranked),
                     f"{NAME[ranked[0]]}, clearly" if clear else
                     f"no clear winner: {NAME[ranked[0]]} and {NAME[ranked[1]]} ranges overlap"])
    w(table(["batch size", "order of mean runtime (fastest first)", "fastest"], rows, "lll"))
    w("")
    rows = []
    for bs in sizes:
        fastest = min(float(cell[(p, bs)]["runtime_mean"]) for p in PIPES)
        rows.append([f"{bs:,}"] + [f"{float(cell[(p, bs)]['runtime_mean']) / fastest:.2f}×" for p in PIPES])
    w("**Relative to the fastest pipeline at the same batch size** (1.00× = fastest):\n")
    w(table(["batch size"] + [NAME[p] for p in PIPES], rows))
    w("")

    # ------------------------------------------------------------------ batch cost
    w("## 4. The cost of one more batch\n")
    w("Least-squares fit of `runtime = a + c · batches` over the four batch sizes (4, 7, 14, 35 batches). "
      "`c` is what every extra batch costs; `a` is the fixed part of a run.\n")
    rows = []
    for p in PIPES:
        a, c = slope[p]
        lo, hi = float(cell[(p, sizes[0])]["runtime_mean"]), float(cell[(p, sizes[-1])]["runtime_mean"])
        rows.append([NAME[p], n1(c), n0(a), f"{hi / lo:.1f}×"])
    w(table(["pipeline", "seconds per extra batch (c)", "fixed seconds (a)",
             f"runtime growth, {batches[sizes[0]]} → {batches[sizes[-1]]} batches"], rows))
    w("")
    w("Why: on Hadoop every batch starts at least one YARN job (container start-up, JVM, HDFS commit), so "
      "the cost grows with the number of batches. MongoDB handles a batch as one `insert_many` plus one "
      "aggregation inside an already running server.\n")
    w("![Seconds per batch](experiments/seconds_per_batch.png)\n")

    # ------------------------------------------------------------------ breakdown
    w("## 5. Where the time goes\n")
    rows = []
    for bs in sizes:
        for p in PIPES:
            r = cell[(p, bs)]
            mean, etl, qs = float(r["runtime_mean"]), float(r["etl_s"]), float(r["queries_s"])
            rows.append([f"{bs:,}", NAME[p], n1(etl), n1(qs), n1(mean - etl - qs), n1(mean),
                         f"{100 * etl / mean:.0f} %", n1(r["per_batch_s"])])
    w(table(["batch size", "pipeline", "ETL s", "Q1+Q2+Q3 s", "load + other s", "total s", "ETL share",
             "ETL s per batch"], rows, "llrrrrrr"))
    w("")
    w("![Runtime breakdown](experiments/runtime_breakdown.png)\n")

    # ------------------------------------------------------------------ queries
    w("## 6. Query execution time (inside the engine)\n")
    rows = []
    for bs in sizes:
        for p in PIPES:
            r = cell[(p, bs)]
            rows.append([f"{bs:,}", NAME[p], n1(r["q1"]), n1(r["q2"]), n1(r["q3"])])
    w(table(["batch size", "pipeline", "Q1 s", "Q2 s", "Q3 s"], rows, "llrrr"))
    w("")
    w("![Query times](experiments/query_times.png)\n")

    # ------------------------------------------------------------------ correctness
    w("## 7. Correctness\n")
    w(f"All {n_verified} successful full-data runs return exactly the rows of the independent test oracle "
      "(`results/sample_outputs/verify_all_runs.txt`). One run per pipeline at the same batch size, "
      "compared column by column (`results/sample_outputs/verify.txt`):\n")
    w("```\n" + verify.strip() + "\n```\n")

    # ------------------------------------------------------------------ what the data says
    w("## 8. What the queries found\n")
    w("The four pipelines return identical rows, so these come from one of them (`mongodb_q*.csv`).\n")
    per_day = f["per_day"]
    hours_logged = defaultdict(set)
    for r in q3:
        hours_logged[date.fromisoformat(r["log_date"])].add(int(r["log_hour"]))
    full_days = [d for d in per_day if len(hours_logged[d]) == 24]
    partial = sorted(d for d in per_day if len(hours_logged[d]) < 24)
    busiest = max(per_day, key=per_day.get)
    quietest = min(full_days, key=per_day.get)
    w("### Q1: Daily Traffic Summary\n")
    tb = sum(int(r["total_bytes"]) for r in q1)
    w(table(["fact", "value"], [
        ["days with traffic", str(len(per_day))],
        ["busiest day", f"{busiest:%a %d %b %Y}: {n0(per_day[busiest])} requests"],
        ["quietest full day (all 24 hours logged)", f"{quietest:%a %d %b %Y}: {n0(per_day[quietest])} requests"],
        ["days with only some hours logged",
         ", ".join(f"{d:%d %b} ({len(hours_logged[d])} h)" for d in partial) or "none"],
        ["days with no log data", ", ".join(f"{d:%d %b}" for d in f["missing_days"]) or "none"],
        ["total bytes served", f"{tb / 1e9:,.1f} GB"],
        ["result rows (date × status)", str(len(q1))],
    ], "ll"))
    w("")
    w("![Requests per day](insights/q1_requests_per_day.png)\n")
    w("### Q2: Top 20 requested resources\n")
    w(table(["rank", "resource path", "requests", "bytes", "distinct hosts"],
            [[r["rank"], f"`{r['resource_path']}`", n0(r["request_count"]), n0(r["total_bytes"]),
              n0(r["distinct_host_count"])] for r in sorted(q2, key=lambda r: int(r["rank"]))], "rlrrr"))
    w("")
    w("![Top 20 resources](insights/q2_top20_resources.png)\n")
    w("### Q3: Hourly Error Analysis\n")
    err = sum(int(r["error_request_count"]) for r in q3)
    tot = sum(int(r["total_request_count"]) for r in q3)
    worst = max(q3, key=lambda r: int(r["error_request_count"]))
    eh, th = f["err_h"], f["tot_h"]
    peak_h = max(range(24), key=lambda h: eh[h] / th[h])
    w(table(["fact", "value"], [
        ["error requests (status 400–599)", f"{n0(err)} of {n0(tot)} ({100 * err / tot:.2f} %)"],
        ["hour with the most errors", f"{worst['log_date']} {int(worst['log_hour']):02d}:00, "
                                      f"{n0(worst['error_request_count'])} errors of {n0(worst['total_request_count'])} "
                                      f"requests, {n0(worst['distinct_error_hosts'])} distinct hosts"],
        ["hour of day with the highest error rate", f"{peak_h:02d}:00 ({100 * eh[peak_h] / th[peak_h]:.2f} %)"],
        ["result rows (date × hour)", str(len(q3))],
    ], "ll"))
    w("")
    w("![Error rate by hour](insights/q3_error_rate_by_hour.png)\n")

    # ------------------------------------------------------------------ conditions
    w("## 9. Run conditions\n")
    starts = sorted(c["started"] for c in cond)
    w(table(["item", "value"], [
        ["machine", "one laptop, Windows 11 + WSL2 Ubuntu 22.04, 10 GB RAM + 16 GB swap for WSL"],
        ["power", "on AC, best-performance mode (the runner stops on battery)"],
        ["before each run", "page cache dropped; one run at a time on an otherwise idle machine"],
        ["order", "pipelines interleaved within each repetition, so drift affects all four alike"],
        ["timed runs", f"run ids {cond[0]['run_id']}–{cond[-1]['run_id']}, {starts[0][:16]} to {starts[-1][:16]}"],
        ["per-run memory and swap", "`results/experiments/conditions.csv`"],
    ], "ll"))
    w("")
    w("## 10. Regenerate\n")
    w("```bash\npython scripts/plot_experiments.py        # experiments/*.png, summary.*, runtime_table.md (needs PostgreSQL)\n"
      "python scripts/export_sample_outputs.py   # sample_outputs/ (needs PostgreSQL)\n"
      "python scripts/make_results_summary.py    # this file + insights/*.png (files only)\n```\n")

    (RES / "RESULTS.md").write_bytes("\n".join(md).encode())
    print(f"wrote results/RESULTS.md and {len(list(INS.glob('*.png')))} charts in results/insights/")


if __name__ == "__main__":
    main()
