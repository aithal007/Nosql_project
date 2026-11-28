"""Independent reference implementation (TEST ORACLE) in plain Python.

It is used ONLY by the verification tooling (``logetl selftest`` and
``logetl verify --oracle``) to check that the four real pipelines produce
correct results.  It is never used by, and cannot be selected as, a pipeline.

It implements the canonical rules of ``logetl.spec`` directly with Python's
``re`` module (ASCII mode, DOTALL - the same semantics as java.util.regex /
PCRE for these patterns).
"""
from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path
from typing import Iterable

from logetl import spec
from logetl.batcher import iter_records

LINE_RE = re.compile(spec.python_regex(spec.LINE_REGEX), re.ASCII)
REQ_RE = re.compile(spec.python_regex(spec.REQUEST_REGEX), re.ASCII)
MONTH_NUM = {m: f"{i:02d}" for i, m in enumerate(spec.MONTHS, 1)}


def _nz(v):
    return None if v is None or v == "" else v


def parse_line(line: str) -> dict | None:
    """Parsed record dict, or None when the record is malformed."""
    m = LINE_RE.match(line)
    if not m:
        return None
    host, dd, mon, yyyy, hh, mmss, request, status, nbytes = m.groups()
    log_date = f"{yyyy}-{MONTH_NUM[mon]}-{dd}"
    r = REQ_RE.match(request)
    method, path, proto = (r.groups() if r else (None, None, None))
    return {
        "host": host,
        "timestamp": f"{log_date} {hh}:{mmss}",
        "log_date": log_date,
        "log_hour": int(hh),
        "http_method": _nz(method),
        "resource_path": _nz(path),
        "protocol_version": _nz(proto),
        "status_code": int(status),
        "bytes_transferred": 0 if (nbytes is None or nbytes == "-") else int(nbytes),
    }


def compute(lines: Iterable[str]) -> dict:
    """Return {'total','valid','malformed','Q1','Q2','Q3'} for decoded lines."""
    total = valid = 0
    q1 = defaultdict(lambda: [0, 0])
    q2 = defaultdict(lambda: [0, 0, set()])
    q3 = defaultdict(lambda: [0, 0, set()])
    for line in lines:
        total += 1
        rec = parse_line(line)
        if rec is None:
            continue
        valid += 1
        st, b = rec["status_code"], rec["bytes_transferred"]
        a = q1[(rec["log_date"], st)]
        a[0] += 1
        a[1] += b
        if rec["resource_path"] is not None:
            a = q2[rec["resource_path"]]
            a[0] += 1
            a[1] += b
            a[2].add(rec["host"])
        a = q3[(rec["log_date"], rec["log_hour"])]
        a[1] += 1
        if spec.ERROR_STATUS_MIN <= st <= spec.ERROR_STATUS_MAX:
            a[0] += 1
            a[2].add(rec["host"])
    Q1 = sorted((d, s, c, b) for (d, s), (c, b) in q1.items())
    Q2 = sorted(((p, c, b, len(h)) for p, (c, b, h) in q2.items()),
                key=lambda r: (-r[1], r[0].encode("utf-8")))[:spec.TOP_N]
    Q3 = sorted((d, h, e, t, e / t, len(hs)) for (d, h), (e, t, hs) in q3.items())
    return {"total": total, "valid": valid, "malformed": total - valid, "Q1": Q1, "Q2": Q2, "Q3": Q3,
            "distinct_paths": len(q2), "path_host_pairs": sum(len(h) for _, _, h in q2.values())}


def compute_files(files: Iterable[Path]) -> dict:
    def gen():
        for f in files:
            for rec in iter_records(Path(f)):
                yield rec.decode("utf-8", errors="replace")
    return compute(gen())
