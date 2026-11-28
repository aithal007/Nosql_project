"""Run logging and external command execution."""
from __future__ import annotations

import json
import os
import shlex
import subprocess
import threading
import time
from datetime import datetime
from pathlib import Path


class CommandError(RuntimeError):
    def __init__(self, cmd: list[str], returncode: int, tail: str):
        super().__init__(f"command failed (exit {returncode}): {shlex.join(cmd)}\n--- last output ---\n{tail}")
        self.returncode = returncode


class RunLog:
    """Writes a detailed log file per run and short progress lines to stdout.

    Lines starting with ``@@PROGRESS`` carry a JSON payload; the web UI parses
    them to draw live progress.
    """

    def __init__(self, path: Path | None, echo: bool = True):
        self.path = path
        self.echo = echo
        self._fh = open(path, "a", encoding="utf-8", errors="replace") if path else None
        self._lock = threading.Lock()

    def _write(self, text: str) -> None:
        if self._fh:
            with self._lock:
                self._fh.write(text + "\n")
                self._fh.flush()

    def info(self, msg: str) -> None:
        line = f"{datetime.now().strftime('%H:%M:%S')}  {msg}"
        self._write(line)
        if self.echo:
            print(line, flush=True)

    def detail(self, msg: str) -> None:
        self._write(msg)

    def progress(self, event: str, **payload) -> None:
        payload["event"] = event
        line = "@@PROGRESS " + json.dumps(payload, default=str)
        self._write(line)
        if self.echo:
            print(line, flush=True)

    def close(self) -> None:
        if self._fh:
            self._fh.close()
            self._fh = None


def run_command(cmd: list[str], log: RunLog, env: dict | None = None, cwd: str | os.PathLike | None = None,
                timeout: float | None = None) -> str:
    """Run ``cmd``; stream stdout/stderr into the run log; return stdout.

    Raises :class:`CommandError` (with the tail of the output) on a non-zero exit.
    """
    log.detail(f"$ {shlex.join(cmd)}")
    t0 = time.perf_counter()
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=cwd)
    out_lines: list[str] = []
    tail: list[str] = []

    def pump(stream, collect: bool):
        for raw in iter(stream.readline, b""):
            line = raw.decode("utf-8", errors="replace").rstrip("\n")
            log.detail(("    " if collect else "  ! ") + line)
            if collect:
                out_lines.append(line)
            tail.append(line)
            if len(tail) > 60:
                del tail[:20]
        stream.close()

    threads = [threading.Thread(target=pump, args=(proc.stdout, True), daemon=True),
               threading.Thread(target=pump, args=(proc.stderr, False), daemon=True)]
    for t in threads:
        t.start()
    try:
        rc = proc.wait(timeout=timeout)
    except BaseException:                        # timeout, or the run was interrupted
        proc.kill()
        raise
    for t in threads:
        t.join()
    log.detail(f"  (exit {rc}, {time.perf_counter() - t0:.1f}s)")
    if rc != 0:
        raise CommandError(cmd, rc, "\n".join(tail[-40:]))
    return "\n".join(out_lines)


def which(binary: str) -> str | None:
    for d in os.environ.get("PATH", "").split(os.pathsep):
        p = Path(d) / binary
        if p.is_file() and os.access(p, os.X_OK):
            return str(p)
    return None
