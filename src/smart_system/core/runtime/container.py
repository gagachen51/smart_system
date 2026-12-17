"""Application context: database, auth, transactions, actors and jobs."""

from __future__ import annotations

from contextlib import contextmanager
from datetime import datetime
from typing import Any, Callable, Iterator, Sequence

from ... import __version__
from ..audit import AuditWriter
from ..auth.models import Account, ActorResolver, default_actor_resolver
from ..auth.service import AuthService, BootstrapResult, bootstrap_admin_account
from ..config import BaseSettings
from ..db.database import Database
from ..db.migrate import Migration
from ..types import Actor, Clock, SystemClock
from .scheduler import Scheduler

RepoFactory = Callable[[Any], Any]
EngineFactory = Callable[[Any, AuditWriter, BaseSettings, Clock], Any]
JobCallback = Callable[[Any, datetime], dict[str, Any]]


class AppContext:
    """Wires generic infrastructure to an application's repositories/engine."""

    def __init__(
        self,
        settings: BaseSettings,
        *,
        migrations: Sequence[Migration],
        repo_factory: RepoFactory,
        engine_factory: EngineFactory,
        actor_resolver: ActorResolver | None = None,
        on_account_created: Callable[[Any, Account], None] | None = None,
        job: JobCallback | None = None,
        clock: Clock | None = None,
    ) -> None:
        self.settings = settings
        self.db = Database(settings.resolve_db_path())
        self.clock: Clock = clock or SystemClock()
        self.auth = AuthService(self.db, settings)
        self.started_at = self.clock.now()
        self._migrations = tuple(migrations)
        self._repo_factory = repo_factory
        self._engine_factory = engine_factory
        self._actor_resolver = actor_resolver or default_actor_resolver
        self._on_account_created = on_account_created
        self._job = job
        self.scheduler: Scheduler | None = None
        if settings.scheduler_enabled and job is not None:
            self.scheduler = Scheduler(self, settings.scheduler_interval_seconds)

    def initialize(self) -> list[tuple[str, int]]:
        applied = self.db.migrate(self._migrations)
        self.db.ensure_writable()
        return applied

    def resolve_actor(self, account: Account) -> Actor:
        return self._actor_resolver(account)

    @contextmanager
    def engine(self, *, write: bool = True) -> Iterator[Any]:
        """Yield one engine bound to one transaction (one use case = one tx)."""

        with self.db.transaction(write=write) as conn:
            repo = self._repo_factory(conn)
            audit = AuditWriter(conn)
            yield self._engine_factory(repo, audit, self.settings, self.clock)

    def bootstrap_admin(
        self,
        *,
        account_id: str | None = None,
        password: str | None = None,
    ) -> BootstrapResult:
        return bootstrap_admin_account(
            self.db,
            self.settings,
            account_id=account_id,
            password=password,
            clock=self.clock,
            on_created=self._on_account_created,
        )

    def run_job_once(self, now: datetime | None = None) -> dict[str, Any]:
        if self._job is None:
            return {}
        timestamp = now or self.clock.now()
        with self.engine(write=True) as engine:
            return self._job(engine, timestamp)

    def start_background_jobs(self) -> None:
        if self.scheduler is not None:
            self.scheduler.start()

    def stop_background_jobs(self) -> None:
        if self.scheduler is not None:
            self.scheduler.stop()

    def scheduler_status(self) -> dict[str, Any]:
        if self.scheduler is None:
            return {
                "enabled": False,
                "running": False,
                "interval_seconds": 0,
                "runs": 0,
                "last_run_at": None,
                "last_summary": {},
                "last_error": None,
            }
        return {**self.scheduler.status(), "enabled": True}

    def health(self) -> dict[str, Any]:
        return {
            "status": "ok" if self.db.ping() else "degraded",
            "version": __version__,
            "env": self.settings.env,
            "db": {
                "schema_versions": self.db.schema_versions() if self.db.path.exists() else {},
                "size_bytes": self.db.size_bytes(),
            },
            "uptime_seconds": int((self.clock.now() - self.started_at).total_seconds()),
            "scheduler": self.scheduler_status(),
        }

    def system_status(self) -> dict[str, Any]:
        health = self.health()
        with self.db.read() as conn:
            accounts = int(conn.execute("SELECT COUNT(*) AS c FROM core_accounts").fetchone()["c"])
        return {
            **health,
            "db": {**health["db"], "accounts": accounts},
        }
