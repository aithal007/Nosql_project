"""Write the numbers and plot tables of the final (Phase 2) report from stored results, never typed by hand.

    python docs/report/make_report_numbers.py      (any Python 3.10; no services needed)

Inputs   results/experiments/summary.csv      (scripts/plot_experiments.py, from PostgreSQL, label 'phase2')
         results/experiments/conditions.csv   (scripts/run_experiments.sh: memory and swap per run)
         results/sample_outputs/              (scripts/export_sample_outputs.py: result rows, verify output)
         pipelines/                           (lines of code per pipeline)
Outputs  docs/report/report_numbers.tex       LaTeX macros
         docs/report/data/<pipeline>.dat      one row per batch size, read by pgfplots
"""
from __future__ import annotations

import csv
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
HERE = ROOT / "docs" / "report"
EXP = ROOT / "results" / "experiments"
SAMPLE = ROOT / "results" / "sample_outputs"
PIPES = {"mapreduce": "Mr", "pig": "Pig", "hive": "Hive", "mongodb": "Mongo"}
SIZES = {1_000_000: "A", 500_000: "B", 250_000: "C", 100_000: "D"}   # macro names cannot hold digits
FIRST_PHASE2_RUN = 37
BS = "\\"


def num(x: float, d: int = 1) -> str:
    return f"{float(x):,.{d}f}".replace(",", "{,}")


def code_lines(paths) -> int:
    """Non-blank lines that are not pure comment lines."""
    n = 0
    for p in paths:
        for line in p.read_text(encoding="utf-8").splitlines():
            s = line.strip()
            if s and not s.startswith(("--", "//", "/*", "*", "#")):
                n += 1
    return n


def fit(xs, ys):
    """Least squares y = a + c*x. With 3 runs in every cell, the fit on the cell means equals the fit on all runs."""
    mx, my = sum(xs) / len(xs), sum(ys) / len(ys)
    c = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sum((x - mx) ** 2 for x in xs)
    return my - c * mx, c


def main() -> None:
    rows = list(csv.DictReader((EXP / "summary.csv").open(encoding="utf-8")))
    out: list[tuple[str, str]] = []
    (HERE / "data").mkdir(exist_ok=True)
    breakdown = ["label etl queries rest"]

    for pipe, P in PIPES.items():
        mine = sorted((r for r in rows if r["pipeline"] == pipe), key=lambda r: int(r["batches"]))
        assert len(mine) == 4 and all(int(r["runs"]) == 3 for r in mine), f"{pipe}: matrix incomplete"
        lines = ["batches batchsize mean lo hi perbatch etl queries rest q1 q2 q3"]
        for r in mine:
            S = SIZES[int(r["batch_size"])]
            mean, lo, hi = float(r["runtime_mean"]), float(r["runtime_min"]), float(r["runtime_max"])
            etl, qs = float(r["etl_s"]), float(r["queries_s"])
            vals = {"Mean": mean, "Min": lo, "Max": hi, "Batch": float(r["per_batch_s"]), "Etl": etl,
                    "Queries": qs, "Rest": mean - etl - qs, "Qone": float(r["q1"]), "Qtwo": float(r["q2"]),
                    "Qthree": float(r["q3"])}
            out += [(f"{P}{k}{S}", num(v)) for k, v in vals.items()]
            out.append((f"{P}Spread{S}", num(100 * (hi - lo) / mean, 0)))
            lines.append(f"{r['batches']} {r['batch_size']} {mean:.2f} {mean - lo:.2f} {hi - mean:.2f} "
                         f"{vals['Batch']:.2f} {etl:.2f} {qs:.2f} {vals['Rest']:.2f} "
                         f"{vals['Qone']:.2f} {vals['Qtwo']:.2f} {vals['Qthree']:.2f}")
        (HERE / "data" / f"{pipe}.dat").write_bytes(("\n".join(lines) + "\n").encode())
        a, c = fit([int(r["batches"]) for r in mine], [float(r["runtime_mean"]) for r in mine])
        out += [(f"{P}Slope", num(c)), (f"{P}Icept", num(a, 0)),
                (f"{P}SlopeRaw", f"{c:.3f}"), (f"{P}IceptRaw", f"{a:.3f}")]
        for r in (mine[0], mine[-1]):                       # 4 and 35 batches: the breakdown chart
            etl, qs = float(r["etl_s"]), float(r["queries_s"])
            breakdown.append(f"{pipe}-{r['batches']} {etl:.2f} {qs:.2f} {float(r['runtime_mean']) - etl - qs:.2f}")
        d, a_ = mine[-1], mine[0]           # 35 batches vs 4 batches
        out.append((f"{P}Growth", num(float(d["runtime_mean"]) / float(a_["runtime_mean"]))))

    (HERE / "data" / "breakdown.dat").write_bytes(("\n".join(breakdown) + "\n").encode())
    for bs, S in SIZES.items():
        r = next(r for r in rows if int(r["batch_size"]) == bs)
        out += [(f"Batches{S}", r["batches"]), (f"AvgBatch{S}", num(float(r["avg_batch_size"]), 2))]
    r0 = rows[0]
    out += [("TotalRecords", num(int(r0["records"]), 0)), ("TotalRecordsRaw", r0["records"]), ("MalformedRecords", r0["malformed"]),
            ("ValidRecords", num(int(r0["records"]) - int(r0["malformed"]), 0))]

    for q, name in (("q1", "Qone"), ("q2", "Qtwo"), ("q3", "Qthree")):
        n = sum(1 for _ in (SAMPLE / f"mongodb_{q}.csv").open(encoding="utf-8")) - 1
        out.append((f"Rows{name}", num(n, 0)))

    text = (SAMPLE / "verify_all_runs.txt").read_text(encoding="utf-8")
    out.append(("VerifiedRuns", re.search(r"All (\d+) successful full-data runs", text).group(1)))
    assert "RESULT: EVERY RUN EQUALS THE TEST ORACLE" in text

    cond = [c for c in csv.DictReader((EXP / "conditions.csv").open(encoding="utf-8"))
            if int(c["run_id"]) >= FIRST_PHASE2_RUN]
    ok = [c for c in cond if c["exit_code"] == "0"]
    out += [("TimedRuns", str(len(ok))), ("PeakUsedMB", num(max(int(c["peak_used_mb"]) for c in ok), 0)),
            ("PeakSwapMB", str(max(int(c["peak_swap_mb"]) for c in ok))),
            ("FirstRunId", ok[0]["run_id"]), ("LastRunId", ok[-1]["run_id"])]

    pl = ROOT / "pipelines"
    loc = {"pig": code_lines(sorted(pl.glob("pig/*.pig"))),
           "mapreduce": code_lines(sorted(pl.glob("mapreduce/src/**/*.java"))),
           "hive": code_lines(sorted(pl.glob("hive/*.hql"))),
           "mongodb": code_lines(sorted(pl.glob("mongodb/*.json")))}
    eng = ROOT / "logetl" / "engines"
    for p, P in PIPES.items():
        out += [(f"{P}Loc", str(loc[p])), (f"{P}AdapterLoc", str(code_lines([eng / f"{p}.py"])))]
    out.append(("HadoopCommonLoc", str(code_lines([eng / "hadoop_common.py"]))))
    out.append(("SharedLoc", num(code_lines(sorted((ROOT / "logetl").glob("*.py")) + [eng / "base.py"]), 0)))

    body = "".join(f"{BS}newcommand{{{BS}{k}}}{{{v}}}\n" for k, v in out)
    head = "% generated by docs/report/make_report_numbers.py -- do not edit\n"
    (HERE / "report_numbers.tex").write_bytes((head + body).encode())
    print(f"wrote {len(out)} macros and {len(PIPES)} plot tables")


if __name__ == "__main__":
    main()
