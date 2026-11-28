"""Build tests/fixtures/edge_cases.log: real edge-case lines from the official
dataset plus a few synthetic malformed / boundary lines.

Usage:  python tests/make_fixture.py data/raw/NASA_access_log_Jul95.gz data/raw/NASA_access_log_Aug95.gz
"""
from __future__ import annotations

import gzip
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parent / "fixtures" / "edge_cases.log"

WANT = {  # category -> predicate on raw bytes line, how many to take
    "normal": (lambda b: b.count(b" ") == 9 and b'HTTP/1.0" 200 ' in b, 5),
    "no_protocol": (lambda b: b'"GET /' in b and b' HTTP/' not in b and b'" 200 ' in b, 2),
    "bytes_dash": (lambda b: b.endswith(b" -") and b'" 304 -' in b, 2),
    "status_404": (lambda b: b'" 404 -' in b, 2),
    "status_500": (lambda b: b'" 500 ' in b, 1),
    "many_tokens": (lambda b: b"wais.pl?" in b and b'" 200 ' in b and b.split(b'"')[1].count(b" ") >= 3, 2),
    "glued_from": (lambda b: b"HTTP/1.0From:" in b, 1),
    "http_v": (lambda b: b"HTTP/V1.0" in b, 1),
    "http_star": (lambda b: b"HTTP/*" in b, 1),
    "inner_quote": (lambda b: b.count(b'"') > 2, 2),
    "soh_byte": (lambda b: b"\x01" in b, 2),
    "tab_byte": (lambda b: b"\t" in b, 1),
    "non_utf8": (lambda b: any(c >= 0x80 for c in b), 4),
    "post": (lambda b: b'"POST ' in b, 1),
    "head": (lambda b: b'"HEAD ' in b, 1),
    "multi_space": (lambda b: b"   HTTP/1.0" in b, 1),
    "one_token": (lambda b: b'] "1/history' in b, 1),
    "truncated": (lambda b: b == b"alyssa.p", 1),
}

SYNTHETIC = [
    b'synthetic.host - - [01/Jul/1995:23:59:59 -0400] "GET /no/bytes/field HTTP/1.0" 200',   # bytes absent -> 0
    b'synthetic.host - - [01/Jul/1995:00:00:00 -0400] "" 400 -',                            # empty request
    b'synthetic.host - - [01/Jul/1995:00:00:00 -0400] "   " 400 -',                         # blank request
    b'synthetic.host - - [01/Foo/1995:00:00:00 -0400] "GET / HTTP/1.0" 200 10',             # bad month
    b'synthetic.host - - [01/Jul/1995:00:00:00 -0400] "GET / HTTP/1.0" 2x0 10',             # bad status
    b'synthetic.host - - [01/Jul/1995:00:00:00 -0400] "GET / HTTP/1.0" 200 10 ',            # trailing space
    b'synthetic.host - - [1/Jul/1995:00:00:00 -0400] "GET / HTTP/1.0" 200 10',              # 1-digit day
    b'',                                                                                    # empty line
    b'synthetic.host - - [31/Aug/1995:23:00:00 -0400] "GET /HTTP/1.0 HTTP/1.1" 599 7',      # 599 = error
    b'synthetic.host - - [31/Aug/1995:23:00:01 -0400] "GET /x HTTP/1.1" 399 7',             # 399 = not error
]


def main(paths: list[str]) -> None:
    got: dict[str, list[bytes]] = {k: [] for k in WANT}
    for p in paths:
        with gzip.open(p, "rb") as fh:
            for raw in fh:
                b = raw.rstrip(b"\n")
                for cat, (pred, n) in WANT.items():
                    if len(got[cat]) < n and pred(b) and b not in got[cat]:
                        got[cat].append(b)
    lines = [ln for cat in WANT for ln in got[cat]] + SYNTHETIC
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_bytes(b"\n".join(lines) + b"\n")
    for cat in WANT:
        print(f"{cat:12s} {len(got[cat])}")
    print(f"wrote {len(lines)} lines -> {OUT}")


if __name__ == "__main__":
    main(sys.argv[1:])
