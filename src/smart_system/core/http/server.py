"""HTTP server launcher; uvicorn is imported only when serving."""

from __future__ import annotations

from typing import Any


def run_server(app: Any, *, host: str, port: int, log_level: str = "info") -> None:
    import uvicorn

    uvicorn.run(app, host=host, port=port, log_level=log_level)
