"""Typed query outputs + validation shared by every engine.

Engines return their raw result rows (strings from text files for the Hadoop
pipelines, typed values for MongoDB).  ``normalize`` converts them to the
fixed output schema and *validates* them; it never re-computes, re-sorts or
re-ranks anything - that work belongs to the engine.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime

from logetl import spec


@dataclass
class QueryOutput:
    query_id: str
    rows: list[tuple]
    started_at: datetime
    finished_at: datetime
    duration_seconds: float
    meta: dict = field(default_factory=dict)

    @property
    def name(self) -> str:
        return spec.QUERIES[self.query_id]["name"]


class ResultValidationError(ValueError):
    pass


def _to_int(v) -> int:
    if isinstance(v, bool):
        raise ResultValidationError(f"unexpected boolean {v!r}")
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        if not v.is_integer():
            raise ResultValidationError(f"expected an integer, got {v!r}")
        return int(v)
    return int(str(v).strip())


def _to_float(v) -> float:
    return float(v) if not isinstance(v, str) else float(v.strip())


def _to_date(v) -> date:
    if isinstance(v, date):
        return v
    return date.fromisoformat(str(v).strip())


def split_tsv(lines: list[str], ncols: int) -> list[list[str]]:
    rows = []
    for ln in lines:
        parts = ln.split("\t")
        if len(parts) != ncols:
            raise ResultValidationError(f"expected {ncols} tab-separated columns, got {len(parts)}: {ln[:200]!r}")
        rows.append(parts)
    return rows


def normalize(query_id: str, rows) -> list[tuple]:
    """Convert + validate raw rows into the canonical output schema."""
    out: list[tuple] = []
    if query_id == "Q1":
        for r in rows:
            log_date, status, cnt, byts = r
            out.append((_to_date(log_date), _to_int(status), _to_int(cnt), _to_int(byts)))
        keys = [(r[0], r[1]) for r in out]
        if len(set(keys)) != len(keys):
            raise ResultValidationError("Q1: duplicate (log_date, status_code) groups")
        out.sort(key=lambda r: (r[0], r[1]))          # presentation order only
    elif query_id == "Q2":
        for r in rows:
            path, cnt, byts, hosts = r
            out.append((str(path), _to_int(cnt), _to_int(byts), _to_int(hosts)))
        if len(out) > spec.TOP_N:
            raise ResultValidationError(f"Q2: engine returned {len(out)} rows (> {spec.TOP_N})")
        for a, b in zip(out, out[1:]):                # ranking must come from the engine
            if (a[1] < b[1]) or (a[1] == b[1] and a[0].encode() > b[0].encode()):
                raise ResultValidationError("Q2: engine output is not ordered by count desc, path asc")
    elif query_id == "Q3":
        for r in rows:
            log_date, hour, err, total, rate, ehosts = r
            row = (_to_date(log_date), _to_int(hour), _to_int(err), _to_int(total),
                   _to_float(rate), _to_int(ehosts))
            if not (0 <= row[1] <= 23) or row[2] > row[3] or not (0.0 <= row[4] <= 1.0) or row[5] > row[2]:
                raise ResultValidationError(f"Q3: inconsistent row {row}")
            out.append(row)
        keys = [(r[0], r[1]) for r in out]
        if len(set(keys)) != len(keys):
            raise ResultValidationError("Q3: duplicate (log_date, log_hour) groups")
        out.sort(key=lambda r: (r[0], r[1]))
    else:
        raise ValueError(query_id)
    return out
