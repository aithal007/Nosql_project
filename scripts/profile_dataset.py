"""Exploratory profile of the raw NASA logs (used to DESIGN the parsing rules).

This script is documentation/analysis only - no pipeline uses it and it does
not modify or pre-process the input.  It writes results/dataset_profile.json.

    python scripts/profile_dataset.py
"""
from __future__ import annotations

import gzip
import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from logetl import spec  # noqa: E402
from logetl.batcher import iter_records  # noqa: E402
from logetl.config import load_config  # noqa: E402

LINE = re.compile(spec.python_regex(spec.LINE_REGEX), re.ASCII)
REQ = re.compile(spec.python_regex(spec.REQUEST_REGEX), re.ASCII)


def main() -> None:
    cfg = load_config()
    prof = {"files": {}, "categories": Counter(), "status": Counter(), "methods": Counter(),
            "protocols": Counter(), "request_tokens": Counter(), "malformed_examples": []}
    total = 0
    for f in cfg.input_files:
        n = 0
        with gzip.open(f, "rb") if f.suffix == ".gz" else open(f, "rb") as fh:
            raw_bytes = sum(len(chunk) for chunk in iter(lambda: fh.read(1 << 20), b""))
        for rec in iter_records(f):
            n += 1
            c = prof["categories"]
            if b"\x01" in rec:
                c["lines_with_0x01_byte"] += 1
            if b"\t" in rec:
                c["lines_with_tab"] += 1
            if any(b >= 0x80 for b in rec):
                c["lines_with_non_ascii_bytes"] += 1
            s = rec.decode("utf-8", errors="replace")
            m = LINE.match(s)
            if not m:
                c["malformed"] += 1
                prof["malformed_examples"].append({"file": f.name, "line_no_in_file": n, "text": s[:200]})
                continue
            req, status, nbytes = m.group(7), m.group(8), m.group(9)
            prof["status"][status] += 1
            if nbytes == "-":
                c["bytes_dash"] += 1
            if nbytes is None:
                c["bytes_missing"] += 1
            if '"' in req:
                c["request_with_inner_quote"] += 1
            toks = req.split()
            prof["request_tokens"][str(min(len(toks), 4)) + ("+" if len(toks) >= 4 else "")] += 1
            method, path, proto = REQ.match(req).groups()
            prof["methods"][method if method in ("GET", "HEAD", "POST") else "(other/garbage)"] += 1
            prof["protocols"][proto or "(none)"] += 1
            if path is None:
                c["no_resource_path"] += 1
            elif proto is None and re.fullmatch(r"HTTP/\d\.\d", path):
                c["empty_path_before_protocol"] += 1
            if len(toks) >= 3 and toks[2].startswith("HTTP/1.0From:"):
                c["protocol_glued_to_From_header"] += 1
            if len(toks) >= 3 and toks[-1] in ("HTTP/V1.0", "HTTP/*"):
                c["invalid_protocol_token_" + toks[-1]] += 1
        prof["files"][f.name] = {"records": n, "uncompressed_bytes": raw_bytes}
        total += n
    prof["total_records"] = total
    out = {k: (dict(v) if isinstance(v, Counter) else v) for k, v in prof.items()}
    path = ROOT / "results" / "dataset_profile.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(out, indent=2), encoding="utf-8")
    print(json.dumps(out, indent=2))


if __name__ == "__main__":
    main()
