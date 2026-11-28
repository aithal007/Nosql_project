"""Summarise the experiment runs stored in PostgreSQL (label='phase2') into
tables and charts under results/experiments/.

    python scripts/plot_experiments.py
"""
from __future__ import annotations

import statistics
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import matplotlib  # noqa: E402

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

from logetl import spec  # noqa: E402
from logetl.config import load_config  # noqa: E402
from logetl.db import Store  # noqa: E402

OUT = ROOT / "results" / "experiments"
OUT.mkdir(parents=True, exist_ok=True)
# one colour per pipeline, the same in the README, report and slides; markers keep them apart without colour
COLORS = {"mapreduce": "#2B6CB0", "pig": "#B03A7A", "hive": "#B4741A", "mongodb": "#2F7D4F"}
MARKERS = {"mapreduce": "o", "pig": "s", "hive": "^", "mongodb": "D"}
ORDER = ["mapreduce", "pig", "hive", "mongodb"]


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="y", color="#e5e7eb")
    ax.set_axisbelow(True)


def main() -> None:
    s = Store(load_config().pg_dsn)
    runs = s._all("SELECT * FROM etl_run WHERE status='SUCCESS' AND label='phase2' ORDER BY run_id")
    if not runs:
        print("no experiment runs found")
        return
    batches = s._all("""SELECT b.run_id, sum(b.duration_seconds) AS etl_s, avg(b.duration_seconds) AS per_batch_s
                        FROM etl_batch b JOIN etl_run r USING (run_id)
                        WHERE r.label='phase2' AND r.status='SUCCESS' GROUP BY b.run_id""")
    queries = s._all("""SELECT q.run_id, q.query_id, q.duration_seconds FROM query_execution q
                        JOIN etl_run r USING (run_id)
                        WHERE r.label='phase2' AND r.status='SUCCESS' AND q.batch_id = r.num_batches""")
    etl = {b["run_id"]: (float(b["etl_s"]), float(b["per_batch_s"])) for b in batches}
    qt = defaultdict(dict)
    for q in queries:
        qt[q["run_id"]][q["query_id"]] = float(q["duration_seconds"])

    # ---- aggregate per (pipeline, batch size)
    agg = defaultdict(list)
    for r in runs:
        agg[(r["pipeline"], r["batch_size"])].append(r)
    rows = []
    for (p, bs), rs in sorted(agg.items(), key=lambda kv: (-kv[0][1], ORDER.index(kv[0][0]))):
        rts = [float(r["runtime_seconds"]) for r in rs]
        e = [etl[r["run_id"]][0] for r in rs]
        pb = [etl[r["run_id"]][1] for r in rs]
        q = [sum(qt[r["run_id"]].values()) for r in rs]
        rows.append({
            "pipeline": p, "batch_size": bs, "batches": rs[0]["num_batches"], "avg_batch_size": float(rs[0]["avg_batch_size"]),
            "runs": len(rs), "runtime_mean": statistics.mean(rts), "runtime_min": min(rts), "runtime_max": max(rts),
            "runtime_sd": statistics.stdev(rts) if len(rts) > 1 else 0.0,
            "etl_s": statistics.mean(e), "per_batch_s": statistics.mean(pb), "queries_s": statistics.mean(q),
            "q1": statistics.mean(qt[r["run_id"]]["Q1"] for r in rs), "q2": statistics.mean(qt[r["run_id"]]["Q2"] for r in rs),
            "q3": statistics.mean(qt[r["run_id"]]["Q3"] for r in rs),
            "malformed": rs[0]["malformed_records"], "records": rs[0]["total_records"],
        })

    # ---- markdown + csv tables
    md = ["| batch size | batches | avg batch size | pipeline | runs | runtime mean (s) | min | max | ETL total (s) | "
          "per batch (s) | Q1 (s) | Q2 (s) | Q3 (s) |", "|" + "---|" * 13]
    for r in rows:
        md.append(f"| {r['batch_size']:,} | {r['batches']} | {r['avg_batch_size']:,.2f} | {r['pipeline']} | {r['runs']} | "
                  f"{r['runtime_mean']:.1f} | {r['runtime_min']:.1f} | {r['runtime_max']:.1f} | {r['etl_s']:.1f} | "
                  f"{r['per_batch_s']:.1f} | {r['q1']:.1f} | {r['q2']:.1f} | {r['q3']:.1f} |")
    (OUT / "summary.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    with open(OUT / "summary.csv", "w", encoding="utf-8") as fh:
        fh.write(",".join(rows[0].keys()) + "\n")
        for r in rows:
            fh.write(",".join(str(v) for v in r.values()) + "\n")

    sizes = sorted({r["batch_size"] for r in rows})
    by = {(r["pipeline"], r["batch_size"]): r for r in rows}

    # ---- compact pivot (batch size x pipeline) for the README
    piv = ["| batch size | batches | avg batch size | " + " | ".join(ORDER) + " |", "|---|---|---|" + "---|" * len(ORDER)]
    for bs in sorted(sizes, reverse=True):
        r0 = next(r for r in rows if r["batch_size"] == bs)
        cells = []
        for p in ORDER:
            r = by.get((p, bs))
            cells.append("-" if not r else (f"{r['runtime_mean']:.1f} s" + (f" (n={r['runs']}, {r['runtime_min']:.0f}-"
                                                                           f"{r['runtime_max']:.0f})" if r["runs"] > 1 else "")))
        piv.append(f"| {bs:,} | {r0['batches']} | {r0['avg_batch_size']:,.2f} | " + " | ".join(cells) + " |")
    (OUT / "runtime_table.md").write_text("\n".join(piv) + "\n", encoding="utf-8")

    # ---- chart 1: runtime vs batch size
    fig, ax = plt.subplots(figsize=(7.2, 3.6))
    for p in ORDER:
        xs = [b for b in sizes if (p, b) in by]
        ax.plot(xs, [by[(p, b)]["runtime_mean"] for b in xs], marker=MARKERS[p], color=COLORS[p], label=p, linewidth=2)
    ax.set_xscale("log")
    ax.set_xticks(sizes)
    ax.set_xticklabels([f"{b // 1000:,}k" for b in sizes])
    ax.set_xlabel("batch size (records)  -  fewer, larger batches to the right")
    ax.set_ylabel("runtime (s)")
    ax.legend(frameon=False, ncol=4, loc="upper right")
    style(ax)
    fig.savefig(OUT / "runtime_vs_batch_size.png", dpi=160, bbox_inches="tight")
    plt.close(fig)

    # ---- chart 2: breakdown at the reference batch size (500k if present)
    ref = 500_000 if any(r["batch_size"] == 500_000 for r in rows) else sizes[len(sizes) // 2]
    fig, ax = plt.subplots(figsize=(7.2, 3.2))
    ps = [p for p in ORDER if (p, ref) in by]
    etl_v = [by[(p, ref)]["etl_s"] for p in ps]
    q_v = [by[(p, ref)]["queries_s"] for p in ps]
    other = [max(by[(p, ref)]["runtime_mean"] - e - q, 0) for p, e, q in zip(ps, etl_v, q_v)]
    ax.barh(ps, etl_v, color="#2563eb", label="ETL (all batches)")
    ax.barh(ps, q_v, left=etl_v, color="#d97706", label="Q1+Q2+Q3")
    ax.barh(ps, other, left=[e + q for e, q in zip(etl_v, q_v)], color="#9ca3af", label="load/other")
    for i, p in enumerate(ps):
        ax.text(by[(p, ref)]["runtime_mean"] + 2, i, f"{by[(p, ref)]['runtime_mean']:.0f} s", va="center", fontsize=9)
    ax.set_xlabel(f"seconds (batch size {ref:,})")
    ax.invert_yaxis()
    ax.legend(frameon=False, ncol=3, loc="lower center", bbox_to_anchor=(0.5, 1.0))   # above the bars, never on them
    ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(OUT / "runtime_breakdown.png", dpi=160, bbox_inches="tight")
    plt.close(fig)

    # ---- chart 3: seconds per batch vs batch size
    fig, ax = plt.subplots(figsize=(7.2, 3.2))
    for p in ORDER:
        xs = [b for b in sizes if (p, b) in by]
        ax.plot(xs, [by[(p, b)]["per_batch_s"] for b in xs], marker=MARKERS[p], color=COLORS[p], label=p, linewidth=2)
    ax.set_xscale("log")
    ax.set_xticks(sizes)
    ax.set_xticklabels([f"{b // 1000:,}k" for b in sizes])
    ax.set_xlabel("batch size (records)")
    ax.set_ylabel("seconds per batch (ETL)")
    ax.legend(frameon=False, ncol=4)
    style(ax)
    fig.savefig(OUT / "seconds_per_batch.png", dpi=160, bbox_inches="tight")
    plt.close(fig)

    # ---- chart 4: query times
    fig, ax = plt.subplots(figsize=(7.2, 3.0))
    w = 0.2
    for i, p in enumerate(ps):
        vals = [by[(p, ref)][k] for k in ("q1", "q2", "q3")]
        ax.bar([x + (i - 1.5) * w for x in range(3)], vals, width=w, color=COLORS[p], label=p)
    ax.set_xticks(range(3))
    ax.set_xticklabels(["Q1 daily traffic", "Q2 top-20 resources", "Q3 hourly errors"])
    ax.set_ylabel("seconds")
    ax.legend(frameon=False, ncol=4)
    style(ax)
    fig.savefig(OUT / "query_times.png", dpi=160, bbox_inches="tight")
    plt.close(fig)
    print("\n".join(md))
    print(f"\ncharts + tables written to {OUT}")


if __name__ == "__main__":
    main()
