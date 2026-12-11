"""Progress reporting and cancellation shared by the long-running operations."""

from __future__ import annotations

from dataclasses import dataclass
import threading
from typing import Callable, Literal, Optional


@dataclass(frozen=True)
class Progress:
    stage: str          # "connect", "erase", "program", "verify", "commit", "backup", "reconnect"
    done: int
    total: int
    bytes_per_s: float = 0.0

    @property
    def fraction(self) -> float:
        return self.done / self.total if self.total else 0.0


class Cancelled(Exception):
    """The user cancelled the operation before anything irreversible happened."""


ProgressFn = Callable[[Progress], None]
LogFn = Callable[[str], None]
LogLevel = Literal["info", "warning", "error", "success"]


def _noop(_arg: object) -> None:
    pass


class Reporter:
    """Bundles the callbacks so engine code can call report.log(...) without None checks."""

    def __init__(self, progress: Optional[ProgressFn] = None, log: Optional[LogFn] = None,
                 cancel: Optional[threading.Event] = None, *,
                 log_entry: Optional[Callable[[str, LogLevel], None]] = None) -> None:
        self.progress = progress or _noop
        self._log = log or _noop
        self._log_entry = log_entry
        self.cancel = cancel or threading.Event()

    def log(self, text: str, level: LogLevel = "info") -> None:
        self._log(text)
        if self._log_entry is not None:
            self._log_entry(text, level)

    def check_cancel(self) -> None:
        if self.cancel.is_set():
            raise Cancelled("Operation cancelled")
