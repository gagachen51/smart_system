"""Runtime configuration with no framework or business dependencies.

Design rules
------------
* Settings are parsed once at startup and are immutable afterwards.
* Precedence: process environment > optional ``.env`` file > defaults.
* Relative database and credential paths are always resolved against the
  project root, never against the current working directory.
* Production refuses unsafe defaults (insecure cookie flag or demo mode).
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field, replace
from pathlib import Path

from .errors import ConfigError

DEFAULT_ENV_PREFIX = "SMART_SYSTEM"

ENV_ALIASES = {
    "development": "development",
    "dev": "development",
    "test": "test",
    "production": "production",
    "prod": "production",
}


def default_project_root() -> Path:
    """Return the repository root for the ``src/<package>/core/config.py`` layout."""

    return Path(__file__).resolve().parents[3]


def normalize_env(raw: str | None) -> str:
    value = (raw or "").strip().lower()
    canonical = ENV_ALIASES.get(value)
    if canonical is None:
        allowed = "/".join(ENV_ALIASES)
        raise ConfigError(f"Invalid environment {raw!r}; allowed: {allowed}")
    return canonical


def env_file_path(prefix: str, project_root: Path) -> Path:
    override = os.environ.get(f"{prefix}_ENV_FILE", "").strip()
    return Path(override).expanduser() if override else project_root / ".env"


def load_env_file(path: Path, *, prefix: str = DEFAULT_ENV_PREFIX) -> None:
    """Load simple ``KEY=VALUE`` lines without overriding process env vars."""

    try:
        text = path.read_text(encoding="utf-8-sig")
    except (OSError, UnicodeError):
        return
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        key, sep, value = line.partition("=")
        if not sep:
            continue
        key = key.strip()
        if not key or key in os.environ:
            continue
        value = value.strip()
        if len(value) >= 2 and value[0] == value[-1] and value[0] in {'"', "'"}:
            value = value[1:-1]
        os.environ[key] = value


def _clean_prefix(prefix: str) -> str:
    cleaned = (prefix or "").strip().upper()
    if not cleaned or not all(ch.isalnum() or ch == "_" for ch in cleaned):
        raise ConfigError(f"Invalid environment prefix: {prefix!r}")
    return cleaned


def _env_str(prefix: str, name: str, default: str) -> str:
    value = os.getenv(f"{prefix}_{name}")
    return default if value is None or value == "" else value


def _env_int(prefix: str, name: str, default: int, *, minimum: int, maximum: int) -> int:
    raw = os.getenv(f"{prefix}_{name}")
    if raw is None or raw == "":
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise ConfigError(f"{prefix}_{name} must be an integer, got {raw!r}") from exc
    if not minimum <= value <= maximum:
        raise ConfigError(f"{prefix}_{name} must be in [{minimum}, {maximum}], got {value}")
    return value


def _env_bool(prefix: str, name: str, default: bool) -> bool:
    raw = os.getenv(f"{prefix}_{name}")
    if raw is None or raw == "":
        return default
    normalised = raw.strip().lower()
    if normalised in {"1", "true", "yes", "on"}:
        return True
    if normalised in {"0", "false", "no", "off"}:
        return False
    raise ConfigError(f"{prefix}_{name} must be a boolean, got {raw!r}")


def _env_csv(prefix: str, name: str, default: tuple[str, ...]) -> tuple[str, ...]:
    raw = os.getenv(f"{prefix}_{name}")
    if raw is None or not raw.strip():
        return default
    return tuple(item.strip() for item in raw.split(",") if item.strip())


DEFAULT_CORS_ORIGINS: tuple[str, ...] = (
    "http://127.0.0.1:8080",
    "http://localhost:8080",
)


@dataclass(frozen=True, slots=True)
class BaseSettings:
    """Generic runtime settings.  Business settings belong in a subclass."""

    env: str = "development"
    db_path: Path = Path("var/app.db")
    host: str = "127.0.0.1"
    port: int = 8010
    log_level: str = "INFO"
    log_json: bool = False
    session_idle_minutes: int = 30
    session_absolute_hours: int = 8
    cookie_name: str = "app_session"
    csrf_cookie_name: str = "app_csrf"
    cookie_secure: bool = False
    trust_proxy: bool = False
    scheduler_enabled: bool = True
    scheduler_interval_seconds: int = 60
    public_base_url: str = ""
    cors_origins: tuple[str, ...] = DEFAULT_CORS_ORIGINS
    demo_mode: bool = False
    initial_admin_id: str = "admin"
    credentials_file: Path = Path("initial_admin_credentials.txt")
    project_root: Path = field(default_factory=default_project_root, repr=False, compare=False)

    @property
    def is_production(self) -> bool:
        return self.env in {"production", "prod"}

    @property
    def is_test(self) -> bool:
        return self.env == "test"

    @classmethod
    def from_env(
        cls,
        *,
        prefix: str = DEFAULT_ENV_PREFIX,
        project_root: Path | str | None = None,
        env_file: Path | str | None = None,
    ) -> "BaseSettings":
        prefix = _clean_prefix(prefix)
        root = Path(project_root).expanduser().resolve() if project_root else default_project_root().resolve()
        target_env_file = Path(env_file).expanduser() if env_file else env_file_path(prefix, root)
        load_env_file(target_env_file, prefix=prefix)

        env = normalize_env(_env_str(prefix, "ENV", "development"))
        settings = cls(
            env=env,
            db_path=Path(_env_str(prefix, "DB_PATH", "var/app.db")).expanduser(),
            host=_env_str(prefix, "HOST", "127.0.0.1"),
            port=_env_int(prefix, "PORT", 8010, minimum=1, maximum=65535),
            log_level=_env_str(prefix, "LOG_LEVEL", "INFO").strip().upper(),
            log_json=_env_bool(prefix, "LOG_JSON", False),
            session_idle_minutes=_env_int(prefix, "SESSION_IDLE_MINUTES", 30, minimum=5, maximum=720),
            session_absolute_hours=_env_int(prefix, "SESSION_ABSOLUTE_HOURS", 8, minimum=1, maximum=72),
            cookie_secure=_env_bool(prefix, "COOKIE_SECURE", False),
            trust_proxy=_env_bool(prefix, "TRUST_PROXY", False),
            scheduler_enabled=_env_bool(prefix, "SCHEDULER_ENABLED", True),
            scheduler_interval_seconds=_env_int(
                prefix, "SCHEDULER_INTERVAL_SECONDS", 60, minimum=10, maximum=3600
            ),
            public_base_url=_env_str(prefix, "PUBLIC_BASE_URL", "").strip().rstrip("/"),
            cors_origins=_env_csv(prefix, "CORS_ORIGINS", DEFAULT_CORS_ORIGINS),
            demo_mode=_env_bool(prefix, "DEMO_MODE", False),
            initial_admin_id=_env_str(prefix, "INITIAL_ADMIN_ID", "admin").strip() or "admin",
            credentials_file=Path(
                _env_str(prefix, "CREDENTIALS_PATH", "initial_admin_credentials.txt")
            ).expanduser(),
            project_root=root,
        )
        settings.validate()
        return settings

    def validate(self) -> None:
        if self.env not in set(ENV_ALIASES.values()):
            raise ConfigError(f"Invalid environment: {self.env!r}")
        if self.log_level not in {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}:
            raise ConfigError(f"Invalid log level: {self.log_level!r}")
        if not str(self.db_path).strip():
            raise ConfigError("Database path must not be empty")
        if not self.cookie_name or not self.csrf_cookie_name:
            raise ConfigError("Cookie names must not be empty")
        if self.cookie_name == self.csrf_cookie_name:
            raise ConfigError("Session and CSRF cookie names must differ")
        if self.session_absolute_hours * 60 < self.session_idle_minutes:
            raise ConfigError("Absolute session lifetime must not be shorter than idle timeout")
        if self.public_base_url and not self.public_base_url.startswith(("http://", "https://")):
            raise ConfigError("PUBLIC_BASE_URL must start with http:// or https://")
        if self.is_production and not self.cookie_secure:
            raise ConfigError("Production requires COOKIE_SECURE=true")
        if self.is_production and self.demo_mode:
            raise ConfigError("Demo mode is forbidden in production")
        if not str(self.credentials_file).strip():
            raise ConfigError("Credentials path must not be empty")

    def resolve_path(self, path: Path | str) -> Path:
        """Resolve ``path`` against the project root when it is relative."""

        candidate = Path(path).expanduser()
        if candidate.is_absolute():
            return candidate.resolve()
        return (self.project_root / candidate).resolve()

    def resolve_db_path(self) -> Path:
        return self.resolve_path(self.db_path)

    def resolve_credentials_path(self) -> Path:
        return self.resolve_path(self.credentials_file)

    def public_summary(self) -> str:
        return (
            f"env={self.env} demo={self.demo_mode} host={self.host} port={self.port} "
            f"db_file={Path(self.db_path).name} cookie_secure={self.cookie_secure} "
            f"trust_proxy={self.trust_proxy} scheduler={self.scheduler_enabled} "
            f"log_level={self.log_level}"
        )

    def with_db(self, path: Path | str) -> "BaseSettings":
        return replace(self, db_path=Path(path))

    @classmethod
    def for_tests(cls, db_path: Path | str, *, project_root: Path | str | None = None) -> "BaseSettings":
        root = Path(project_root).expanduser().resolve() if project_root else default_project_root().resolve()
        raw = Path(db_path).expanduser()
        resolved = raw if raw.is_absolute() else (root / raw)
        return cls(
            env="test",
            db_path=resolved,
            scheduler_enabled=False,
            scheduler_interval_seconds=60,
            cookie_name="app_test_session",
            csrf_cookie_name="app_test_csrf",
            demo_mode=False,
            credentials_file=resolved.parent / "initial_admin_credentials.txt",
            project_root=root,
        )
