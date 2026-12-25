"""Application settings extend the framework-free kernel settings."""

from __future__ import annotations

import os
import secrets
import sys
from dataclasses import dataclass, replace
from pathlib import Path

from ..core.config import BaseSettings
from ..core.errors import ConfigError

# Replaced by scripts/init_project.py when a new project is generated.
ENV_PREFIX = "SMART_SYSTEM"
MIN_SECRET_KEY_LENGTH = 32
_WEAK_SECRET_MARKERS = ("change-me", "smart-system-local-dev")


def _secret_key_hint() -> str:
    return (
        f"{ENV_PREFIX}_SECRET_KEY must be a random string of at least "
        f"{MIN_SECRET_KEY_LENGTH} characters (generate with: "
        "python -c \"import secrets; print(secrets.token_hex(32))\")"
    )


def _env_str(name: str, default: str) -> str:
    raw = os.getenv(f"{ENV_PREFIX}_{name}")
    return default if raw is None or raw == "" else raw


def _env_int(name: str, default: int, *, minimum: int, maximum: int) -> int:
    raw = os.getenv(f"{ENV_PREFIX}_{name}")
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError:
        return default
    return max(minimum, min(maximum, value))


def _env_bool(name: str, default: bool) -> bool:
    raw = os.getenv(f"{ENV_PREFIX}_{name}")
    if raw is None or raw == "":
        return default
    return raw.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True, slots=True)
class AppSettings(BaseSettings):
    """Application settings: kernel runtime + Agent/RAG configuration.

    Model provider credentials are NOT configured here; they live in the
    ``model_providers`` table and are managed by users from the settings page.
    """

    secret_key: str = ""
    qdrant_path: Path = Path("var/qdrant")
    qdrant_url: str = ""
    qdrant_api_key: str = ""
    model_timeout_seconds: int = 60
    retrieval_top_k: int = 5
    retrieval_candidates: int = 20
    rerank_enabled: bool = True
    asr_model: str = "small"
    asr_model_dir: Path = Path("var/models/whisper")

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
        base = BaseSettings.from_env.__func__(
            cls,
            prefix=prefix,
            project_root=project_root,
            env_file=env_file,
        )
        project_root = base.project_root
        secret_key = _env_str("SECRET_KEY", "").strip()
        if secret_key:
            if len(secret_key) < MIN_SECRET_KEY_LENGTH or any(
                marker in secret_key.lower() for marker in _WEAK_SECRET_MARKERS
            ):
                raise ConfigError(_secret_key_hint())
        elif base.demo_mode or base.is_test:
            secret_key = secrets.token_hex(32)
            print(
                f"WARNING: {ENV_PREFIX}_SECRET_KEY is not set; using an ephemeral "
                "in-process key for demo/test mode only.",
                file=sys.stderr,
            )
        else:
            raise ConfigError(
                f"{ENV_PREFIX}_SECRET_KEY is required outside demo/test mode. "
                + _secret_key_hint()
            )
        qdrant_raw = Path(_env_str("QDRANT_PATH", "var/qdrant")).expanduser()
        qdrant_path = qdrant_raw if qdrant_raw.is_absolute() else (project_root / qdrant_raw).resolve()
        asr_dir_raw = Path(_env_str("ASR_MODEL_DIR", "var/models/whisper")).expanduser()
        asr_model_dir = asr_dir_raw if asr_dir_raw.is_absolute() else (project_root / asr_dir_raw).resolve()
        return replace(
            base,
            secret_key=secret_key,
            qdrant_path=qdrant_path,
            qdrant_url=_env_str("QDRANT_URL", "").strip().rstrip("/"),
            qdrant_api_key=_env_str("QDRANT_API_KEY", ""),
            model_timeout_seconds=_env_int("MODEL_TIMEOUT_SECONDS", 60, minimum=5, maximum=300),
            retrieval_top_k=_env_int("RETRIEVAL_TOP_K", 5, minimum=1, maximum=20),
            retrieval_candidates=_env_int("RETRIEVAL_CANDIDATES", 20, minimum=5, maximum=100),
            rerank_enabled=_env_bool("RERANK_ENABLED", True),
            asr_model=_env_str("ASR_MODEL", "small").strip() or "small",
            asr_model_dir=asr_model_dir,
        )

    @classmethod
    def for_tests(
        cls, db_path: Path | str, *, project_root: Path | str | None = None
    ) -> "AppSettings":
        base = BaseSettings.for_tests.__func__(cls, db_path, project_root=project_root)
        resolved = base.resolve_db_path()
        return replace(
            base,
            secret_key="smart-system-test-secret-key-for-tests-only",
            qdrant_path=resolved.parent / "qdrant",
            asr_model_dir=resolved.parent / "whisper",
        )
