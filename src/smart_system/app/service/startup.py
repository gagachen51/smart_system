"""Application startup recovery hook (Phase 0 frozen slot; TASK-01 owns implementation)."""

from __future__ import annotations

from typing import Any


def recover_interrupted_documents(context: Any) -> dict[str, int]:
    """Recover documents stuck in ``processing`` after a restart.

    Phase 0 default is a no-op; TASK-01 replaces this body with a scan for
    timed-out ``processing`` rows (using ``documents.processing_started_at``)
    and transitions them to ``process_failed``/retryable state.
    """
    return {"recovered": 0}
