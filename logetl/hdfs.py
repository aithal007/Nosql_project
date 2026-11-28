"""Minimal WebHDFS (REST) client.

Used by the controller to stage raw batches into HDFS and to read the small
result files written by Pig / MapReduce / Hive.  Talking REST avoids starting
a JVM (``hdfs dfs ...``) for every file operation.
"""
from __future__ import annotations

import posixpath
from typing import Iterator

import requests


class WebHDFSError(RuntimeError):
    pass


class WebHDFS:
    def __init__(self, base_url: str, user: str, timeout: float = 300.0):
        self.base = base_url.rstrip("/") + "/webhdfs/v1"
        self.user = user
        self.timeout = timeout
        self.session = requests.Session()

    # ------------------------------------------------------------------ utils
    def _url(self, path: str) -> str:
        if not path.startswith("/"):
            raise ValueError(f"HDFS path must be absolute: {path}")
        return self.base + requests.utils.quote(path)

    def _params(self, op: str, **extra) -> dict:
        p = {"op": op, "user.name": self.user}
        p.update({k: v for k, v in extra.items() if v is not None})
        return p

    @staticmethod
    def _check(resp: requests.Response, what: str) -> requests.Response:
        if resp.status_code >= 400:
            raise WebHDFSError(f"WebHDFS {what} failed: HTTP {resp.status_code} {resp.text[:400]}")
        return resp

    # -------------------------------------------------------------- operations
    def ping(self) -> bool:
        try:
            r = self.session.get(self._url("/"), params=self._params("GETFILESTATUS"), timeout=5)
            return r.status_code == 200
        except requests.RequestException:
            return False

    def mkdirs(self, path: str) -> None:
        r = self.session.put(self._url(path), params=self._params("MKDIRS"), timeout=self.timeout)
        self._check(r, f"MKDIRS {path}")

    def delete(self, path: str, recursive: bool = True) -> bool:
        r = self.session.delete(self._url(path), params=self._params(
            "DELETE", recursive=str(recursive).lower()), timeout=self.timeout)
        self._check(r, f"DELETE {path}")
        return bool(r.json().get("boolean"))

    def exists(self, path: str) -> bool:
        r = self.session.get(self._url(path), params=self._params("GETFILESTATUS"), timeout=self.timeout)
        if r.status_code == 404:
            return False
        self._check(r, f"GETFILESTATUS {path}")
        return True

    def list(self, path: str) -> list[dict]:
        r = self.session.get(self._url(path), params=self._params("LISTSTATUS"), timeout=self.timeout)
        self._check(r, f"LISTSTATUS {path}")
        return r.json()["FileStatuses"]["FileStatus"]

    def create(self, path: str, data: bytes, overwrite: bool = True) -> None:
        """Two-step WebHDFS CREATE: NameNode redirect -> DataNode upload."""
        r = self.session.put(self._url(path), params=self._params(
            "CREATE", overwrite=str(overwrite).lower()), allow_redirects=False, timeout=self.timeout)
        if r.status_code != 307:
            self._check(r, f"CREATE {path}")
            raise WebHDFSError(f"CREATE {path}: expected redirect, got HTTP {r.status_code}")
        location = r.headers["Location"]
        r2 = self.session.put(location, data=data, timeout=self.timeout,
                              headers={"Content-Type": "application/octet-stream"})
        self._check(r2, f"CREATE(data) {path}")

    def read(self, path: str) -> bytes:
        r = self.session.get(self._url(path), params=self._params("OPEN"), timeout=self.timeout)
        self._check(r, f"OPEN {path}")
        return r.content

    def iter_part_files(self, directory: str) -> Iterator[str]:
        """Data files of a job output directory (skips _SUCCESS, .crc, hidden)."""
        for st in sorted(self.list(directory), key=lambda s: s["pathSuffix"]):
            name = st["pathSuffix"]
            if st["type"] == "FILE" and not name.startswith(("_", ".")):
                yield posixpath.join(directory, name)

    def read_lines(self, directory: str, keep_empty: bool = False) -> list[str]:
        """All text lines of all part files in a job output directory.

        keep_empty keeps empty lines (an empty raw record is a real malformed
        record) and drops only the empty tail left by a final newline.
        """
        out: list[str] = []
        for f in self.iter_part_files(directory):
            lines = self.read(f).decode("utf-8", errors="replace").split("\n")
            if keep_empty:
                out.extend(lines[:-1] if lines[-1] == "" else lines)
            else:
                out.extend(line for line in lines if line != "")
        return out
