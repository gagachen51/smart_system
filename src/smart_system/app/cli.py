"""Application CLI entry: binds the kernel CLI to this application."""

from __future__ import annotations

from ..core.cli import main as core_main
from .api.app import create_app
from .service.container import build_context, load_settings


def main(argv: list[str] | None = None) -> int:
    return core_main(
        argv,
        settings_factory=load_settings,
        context_factory=build_context,
        application_factory=lambda settings, context: create_app(settings, context),
        program="smart-system",
    )
