"""Application settings extend the framework-free kernel settings."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from ..core.config import BaseSettings

# Replaced by scripts/init_project.py when a new project is generated.
ENV_PREFIX = "SMART_SYSTEM"


@dataclass(frozen=True, slots=True)
class AppSettings(BaseSettings):
    """Business-specific settings would be added here.

    Keep deployment concerns in ``BaseSettings``; keep user-adjustable business
    thresholds in ``app.domain.params`` and hard invariants in
    ``app.domain.rules``.
    """

    @classmethod
    def from_env(
        cls,
        *,
        prefix: str = ENV_PREFIX,
        project_root: Path | str | None = None,
        env_file: Path | str | None = None,
    ) -> "AppSettings":
        # Explicit base call avoids the zero-argument ``super()`` closure bug
        # introduced when a slotted dataclass subclass is recreated.
        return BaseSettings.from_env.__func__(
            cls,
            prefix=prefix,
            project_root=project_root,
            env_file=env_file,
        )
