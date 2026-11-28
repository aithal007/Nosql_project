"""Engine-independent input reader and batch splitter.

The batcher is the only component that touches the raw input files.  It
streams the official files in configuration order and cuts the stream of
records into batches of exactly ``batch_size`` records (the last batch may be
smaller and is still a valid batch).  Batch ids start at 1 and increase by 1.

Record framing is identical to Hadoop's ``LineRecordReader``: a record ends at
``\\n``, ``\\r\\n`` or ``\\r``; a final line without a terminator is still a
record.  The batcher never cleans, filters or converts a record - every line is
handed to the selected engine byte-for-byte, so parsing, cleaning and
malformed-record detection happen inside the selected technology.

Because every pipeline receives the *same* batches, batch ids, batch sizes and
the average batch size are identical across pipelines by construction.
"""
from __future__ import annotations

import gzip
import io
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable, Iterator

_READ_BUFFER = 1 << 20


@dataclass
class Batch:
    batch_id: int
    lines: list[bytes]          # raw records, terminator removed, bytes untouched
    first_line_no: int          # global 1-based record number of lines[0]

    @property
    def size(self) -> int:
        return len(self.lines)

    @property
    def last_line_no(self) -> int:
        return self.first_line_no + len(self.lines) - 1

    def to_bytes(self) -> bytes:
        """Serialise the batch as newline-terminated text (for HDFS upload)."""
        return b"\n".join(self.lines) + b"\n" if self.lines else b""

    def decoded(self) -> list[str]:
        """Records as text, decoded exactly like Hadoop's ``Text.toString()``
        (UTF-8, invalid byte sequences replaced by U+FFFD)."""
        return [ln.decode("utf-8", errors="replace") for ln in self.lines]


def _open(path: Path) -> io.BufferedReader:
    raw = gzip.open(path, "rb") if path.suffix == ".gz" else open(path, "rb")
    return io.BufferedReader(raw, buffer_size=_READ_BUFFER)


def iter_records(path: Path) -> Iterator[bytes]:
    """Yield the records of one file using Hadoop LineRecordReader framing."""
    with _open(path) as fh:
        for chunk in fh:
            if chunk.endswith(b"\n"):
                body = chunk[:-1]
                if body.endswith(b"\r"):
                    body = body[:-1]
            else:                               # last line without terminator
                body = chunk
                if body.endswith(b"\r"):
                    body = body[:-1]
            if b"\r" in body:                   # bare CR is also a terminator
                yield from body.split(b"\r")
            else:
                yield body


class InputBatcher:
    """Iterate over ``files`` and yield :class:`Batch` objects."""

    def __init__(self, files: Iterable[Path], batch_size: int):
        if batch_size < 1:
            raise ValueError("batch size must be >= 1")
        self.files = [Path(f) for f in files]
        self.batch_size = batch_size
        self.records_read = 0
        self.batches_emitted = 0
        missing = [str(f) for f in self.files if not f.exists()]
        if missing:
            raise FileNotFoundError(
                "input file(s) not found: " + ", ".join(missing)
                + "  (run: bash setup/download_dataset.sh)")

    def __iter__(self) -> Iterator[Batch]:
        buf: list[bytes] = []
        first = 1
        for path in self.files:
            for rec in iter_records(path):
                buf.append(rec)
                self.records_read += 1
                if len(buf) == self.batch_size:
                    self.batches_emitted += 1
                    yield Batch(self.batches_emitted, buf, first)
                    first += len(buf)
                    buf = []
        if buf:                                 # final (possibly partial) batch
            self.batches_emitted += 1
            yield Batch(self.batches_emitted, buf, first)


def count_records(files: Iterable[Path]) -> int:
    return sum(1 for f in files for _ in iter_records(Path(f)))
