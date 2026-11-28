"""Unit tests for record framing, batching rules and the canonical grammar.

Run:  python -m unittest discover -s tests -v
"""
import gzip
import tempfile
import unittest
from pathlib import Path

from logetl.batcher import InputBatcher, iter_records
from logetl.results import ResultValidationError, normalize
from tests.reference_oracle import compute_files, parse_line

FIXTURE = Path(__file__).resolve().parent / "fixtures" / "edge_cases.log"


class Framing(unittest.TestCase):
    def _write(self, data: bytes, gz=False) -> Path:
        d = Path(tempfile.mkdtemp())
        p = d / ("x.log.gz" if gz else "x.log")
        if gz:
            with gzip.open(p, "wb") as fh:
                fh.write(data)
        else:
            p.write_bytes(data)
        return p

    def test_hadoop_compatible_terminators(self):
        p = self._write(b"a\nb\r\nc\rd")                 # LF, CRLF, bare CR, no final terminator
        self.assertEqual(list(iter_records(p)), [b"a", b"b", b"c", b"d"])

    def test_empty_line_is_a_record_and_trailing_newline_is_not(self):
        p = self._write(b"a\n\nb\n")
        self.assertEqual(list(iter_records(p)), [b"a", b"", b"b"])

    def test_gzip(self):
        p = self._write(b"x\ny\n", gz=True)
        self.assertEqual(list(iter_records(p)), [b"x", b"y"])

    def test_files_are_not_merged(self):
        p1 = self._write(b"last-line-without-newline")
        p2 = self._write(b"first\n")
        self.assertEqual([b for bt in InputBatcher([p1, p2], 10) for b in bt.lines],
                         [b"last-line-without-newline", b"first"])


class Batching(unittest.TestCase):
    def test_ids_sizes_and_partial_last_batch(self):
        d = Path(tempfile.mkdtemp())
        p1, p2 = d / "a.log", d / "b.log"
        p1.write_bytes(b"".join(b"r%d\n" % i for i in range(7)))
        p2.write_bytes(b"".join(b"s%d\n" % i for i in range(6)))
        batches = list(InputBatcher([p1, p2], 5))           # 13 records -> 5, 5, 3
        self.assertEqual([b.batch_id for b in batches], [1, 2, 3])
        self.assertEqual([b.size for b in batches], [5, 5, 3])
        self.assertEqual([(b.first_line_no, b.last_line_no) for b in batches], [(1, 5), (6, 10), (11, 13)])
        self.assertEqual(batches[1].lines[2], b"s0")         # batches span the file boundary
        avg = sum(b.size for b in batches) / len(batches)
        self.assertAlmostEqual(avg, 13 / 3)

    def test_batch_bytes_round_trip(self):
        p = FIXTURE
        bt = next(iter(InputBatcher([p], 10_000)))
        self.assertEqual(bt.to_bytes(), p.read_bytes())


class Grammar(unittest.TestCase):
    def test_fixture_counts(self):
        r = compute_files([FIXTURE])
        self.assertEqual((r["total"], r["valid"], r["malformed"]), (39, 33, 6))

    def test_standard_line(self):
        rec = parse_line('199.72.81.55 - - [01/Jul/1995:00:00:01 -0400] "GET /history/apollo/ HTTP/1.0" 200 6245')
        self.assertEqual(rec, {"host": "199.72.81.55", "timestamp": "1995-07-01 00:00:01", "log_date": "1995-07-01",
                               "log_hour": 0, "http_method": "GET", "resource_path": "/history/apollo/",
                               "protocol_version": "HTTP/1.0", "status_code": 200, "bytes_transferred": 6245})

    def test_dash_and_missing_bytes_are_zero(self):
        self.assertEqual(parse_line('h - - [01/Jul/1995:00:00:01 -0400] "GET / HTTP/1.0" 304 -')["bytes_transferred"], 0)
        self.assertEqual(parse_line('h - - [01/Jul/1995:00:00:01 -0400] "GET / HTTP/1.0" 200')["bytes_transferred"], 0)

    def test_request_parts_wherever_present(self):
        p = lambda req: parse_line(f'h - - [01/Jul/1995:00:00:01 -0400] "{req}" 200 1')
        self.assertEqual((p("GET /ksc.html")["resource_path"], p("GET /ksc.html")["protocol_version"]), ("/ksc.html", None))
        self.assertEqual(p("GET /a HTTP/1.0From:  <x@y>")["protocol_version"], "HTTP/1.0")
        self.assertEqual(p("GET /htbin/wais.pl?orbit sts71 HTTP/1.0")["resource_path"], "/htbin/wais.pl?orbit")
        self.assertIsNone(p("")["http_method"])

    def test_malformed(self):
        for bad in ["alyssa.p", "", 'h - - [01/Foo/1995:00:00:01 -0400] "GET / HTTP/1.0" 200 1',
                    'h - - [01/Jul/1995:00:00:01 -0400] "GET / HTTP/1.0" 200 1 ']:
            self.assertIsNone(parse_line(bad), bad)


class Validation(unittest.TestCase):
    def test_q2_order_is_enforced(self):
        with self.assertRaises(ResultValidationError):
            normalize("Q2", [("/b", 1, 1, 1), ("/a", 2, 2, 2)])

    def test_q3_consistency(self):
        with self.assertRaises(ResultValidationError):
            normalize("Q3", [("1995-07-01", 0, 5, 4, 1.25, 1)])


if __name__ == "__main__":
    unittest.main()
