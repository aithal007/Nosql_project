"""Engine interface implemented by the four execution technologies."""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from logetl.batcher import Batch
from logetl.config import Config
from logetl.shell import RunLog


class EngineNotReady(RuntimeError):
    """A required service/binary is not available (message contains the fix)."""


@dataclass
class RunContext:
    run_id: int
    pipeline: str
    batch_size: int
    malformed_limit: int = 1000
    valid_by_batch: dict[int, int] = field(default_factory=dict)   # filled as batches finish

    @property
    def tag(self) -> str:
        return f"r{self.run_id:05d}"

    @property
    def last_batch_id(self) -> int:
        return max(self.valid_by_batch) if self.valid_by_batch else 0


@dataclass
class BatchOutcome:
    total: int                      # records the engine saw in this batch
    valid: int
    malformed: int
    malformed_sample: list[str] = field(default_factory=list)


class Engine(ABC):
    """One execution technology.  ALL parsing, cleaning, filtering, grouping and
    aggregation happen inside the technology; the controller only moves raw
    batches in and small result sets out."""

    name: str = ""

    def __init__(self, cfg: Config, log: RunLog):
        self.cfg = cfg
        self.log = log

    # -- lifecycle -------------------------------------------------------------
    def describe(self) -> str:
        return self.name

    def check_ready(self) -> None:
        """Raise EngineNotReady if services/binaries are missing (before the timer starts)."""

    def prepare(self, run: RunContext) -> None:
        """Untimed setup: remove the previous run's staging data, build artifacts, DDL."""

    @abstractmethod
    def process_batch(self, run: RunContext, batch: Batch) -> BatchOutcome:
        """ETL one batch inside the technology (parse + clean + transform + stage)."""

    @abstractmethod
    def run_query(self, run: RunContext, query_id: str, watermark: int) -> list:
        """Execute Q1/Q2/Q3 inside the technology over batches 1..watermark; return raw rows."""

    def finalize(self, run: RunContext, success: bool) -> None:
        """Untimed teardown after the run (optional)."""

    def close(self) -> None:
        """Release client resources (connections)."""

    # -- helpers -----------------------------------------------------------------
    def parsed_batches(self, run: RunContext, watermark: int) -> list[int]:
        """Batches <= watermark that produced at least one valid record."""
        return [b for b, v in sorted(run.valid_by_batch.items()) if b <= watermark and v > 0]
