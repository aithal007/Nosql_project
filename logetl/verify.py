"""Cross-pipeline equivalence check.

Compares the FINAL results (watermark = last batch) of one run per pipeline:
record accounting, batch layout and the three query result sets must be
identical.  Optionally also compares every run with the independent Python
test oracle (tests/reference_oracle.py) computed from the raw input files.
"""
from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from logetl import spec
from logetl.config import PROJECT_ROOT
from logetl.db import Store

KEYS = {
    "Q1": lambda r: (str(r["log_date"]), r["status_code"], r["request_count"], r["total_bytes"]),
    "Q2": lambda r: (r["rank"], r["resource_path"], r["request_count"], r["total_bytes"], r["distinct_host_count"]),
    "Q3": lambda r: (str(r["log_date"]), r["log_hour"], r["error_request_count"], r["total_request_count"],
                     r["error_rate"], r["distinct_error_hosts"]),
}


@dataclass
class Fingerprint:
    run_id: int
    pipeline: str
    batch_size: int
    accounting: tuple
    batches: tuple
    results: dict = field(default_factory=dict)


def fingerprint(store: Store, run_id: int) -> Fingerprint:
    run = store.get_run(run_id)
    wm = run["num_batches"]
    fp = Fingerprint(run_id, run["pipeline"], run["batch_size"],
                     (run["total_records"], run["valid_records"], run["malformed_records"], run["num_batches"],
                      str(run["avg_batch_size"])),
                     tuple((b["batch_id"], b["batch_size"], b["valid_records"], b["malformed_records"])
                           for b in store.get_batches(run_id)))
    for q in spec.QUERY_IDS:
        fp.results[q] = [KEYS[q](r) for r in store.get_results(run_id, q, wm)]
    return fp


def oracle_fingerprint(input_files, use_cache: bool = True) -> dict:
    """Expected results computed by the independent test oracle (cached per input-file version)."""
    files = [Path(f) for f in input_files]
    key = [[f.name, f.stat().st_size, int(f.stat().st_mtime)] for f in files]
    cache = PROJECT_ROOT / "results" / ".oracle_cache.json"
    if use_cache and cache.exists():
        data = json.loads(cache.read_text(encoding="utf-8"))
        if data.get("key") == key:
            return _tuples(data["fingerprint"])
    sys.path.insert(0, str(PROJECT_ROOT))
    from tests.reference_oracle import compute_files  # noqa: E402  (test oracle, not a pipeline)
    o = compute_files(files)
    fp = {
        "stats": {"distinct_paths": o["distinct_paths"], "path_host_pairs": o["path_host_pairs"]},
        "accounting": (o["total"], o["valid"], o["malformed"]),
        "Q1": [(str(d), s, c, b) for d, s, c, b in o["Q1"]],
        "Q2": [(i, p, c, b, h) for i, (p, c, b, h) in enumerate(o["Q2"], 1)],
        "Q3": [(str(d), h, e, t, rate, hs) for d, h, e, t, rate, hs in o["Q3"]],
    }
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({"key": key, "fingerprint": fp}), encoding="utf-8")
    return fp


def _tuples(fp: dict) -> dict:
    out = {"stats": fp["stats"], "accounting": tuple(fp["accounting"])}
    for q in spec.QUERY_IDS:
        out[q] = [tuple(r) for r in fp[q]]
    return out


def _diff(a: list, b: list, limit: int = 3) -> str:
    sa, sb = set(a), set(b)
    only_a, only_b = sorted(sa - sb)[:limit], sorted(sb - sa)[:limit]
    return f"{len(sa - sb)} rows only in A {only_a}; {len(sb - sa)} rows only in B {only_b}"


def compare(fps: list[Fingerprint], oracle: dict | None = None) -> tuple[bool, list[list]]:
    """Return (all_equal, table rows) comparing every fingerprint with the first one."""
    rows, ok = [], True
    ref = fps[0]
    for fp in fps:
        line = [fp.pipeline, fp.run_id, fp.batch_size]
        acc = "OK" if fp.accounting == ref.accounting else f"DIFF {fp.accounting} vs {ref.accounting}"
        bat = "OK" if fp.batches == ref.batches else "DIFF"
        line += [acc, bat]
        ok &= acc == "OK" and bat == "OK"
        for q in spec.QUERY_IDS:
            same = fp.results[q] == ref.results[q]
            line.append(f"OK ({len(fp.results[q])} rows)" if same else "DIFF: " + _diff(fp.results[q], ref.results[q]))
            ok &= same
        if oracle is not None:
            o_ok = (fp.accounting[:3] == oracle["accounting"]
                    and all(fp.results[q] == oracle[q] for q in spec.QUERY_IDS))
            line.append("OK" if o_ok else "DIFF")
            ok &= o_ok
        rows.append(line)
    return ok, rows
