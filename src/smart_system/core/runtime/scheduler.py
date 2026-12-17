"""Optional single-process scheduler for lightweight maintenance jobs."""

from __future__ import annotations

import threading
from datetime import datetime
from typing import TYPE_CHECKING, Any

from ..logging_setup import get_logger, job_var

if TYPE_CHECKING:  # pragma: no cover
    from .container import AppContext

logger = get_logger(__name__)


class Scheduler:
    """Runs one idempotent job at a fixed interval in a daemon thread.

    Set ``scheduler_enabled=False`` (or configure no job) to avoid starting the
    thread in CLI-only or pure library projects.
    """

    def __init__(self, context: "AppContext", interval_seconds: int = 60) -> None:
        self.context = context
        self.interval = max(10, interval_seconds)
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._last_run: datetime | None = None
        self._last_summary: dict[str, Any] = {}
        self._last_error: str | None = None
        self._runs = 0

    def start(self) -> None:
        if self._thread and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(target=self._loop, name="app-scheduler", daemon=True)
        self._thread.start()
        logger.info("scheduler started, interval=%ss", self.interval)

    def stop(self, timeout: float = 5.0) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=timeout)
        logger.info("scheduler stopped")

    def _loop(self) -> None:
        while not self._stop.wait(3):
            try:
                self.run_once()
            except Exception as exc:  # noqa: BLE001 - background loop must survive
                with self._lock:
                    self._last_error = f"{type(exc).__name__}: {exc}"
                logger.exception("scheduler tick failed")
            if self._stop.wait(self.interval):
                break

    def run_once(self, now: datetime | None = None) -> dict[str, Any]:
        job_var.set("sweep")
        try:
            summary = self.context.run_job_once(now)
        finally:
            job_var.set("-")
        with self._lock:
            self._last_run = now or self.context.clock.now()
            self._last_summary = dict(summary)
            self._last_error = None
            self._runs += 1
        return summary

    def status(self) -> dict[str, Any]:
        with self._lock:
            return {
                "running": bool(self._thread and self._thread.is_alive()),
                "interval_seconds": self.interval,
                "runs": self._runs,
                "last_run_at": self._last_run.strftime("%Y-%m-%d %H:%M:%S") if self._last_run else None,
                "last_summary": dict(self._last_summary),
                "last_error": self._last_error,
            }
