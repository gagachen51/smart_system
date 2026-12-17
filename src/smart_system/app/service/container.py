"""Wire application storage and use cases into the kernel runtime."""

from dataclasses import replace
from datetime import datetime
from sqlite3 import Connection

from ...core.auth.models import Account
from ...core.auth.service import create_account as create_kernel_account
from ...core.runtime.container import AppContext as CoreAppContext
from ...core.types import Actor, Clock
from ..config import AppSettings
from ..domain.engine.app_engine import AppEngine
from ..domain.models import AccountProfile, Role
from ..storage.content_repository import AppRepository
from ..storage.migrations import MIGRATIONS
from ..storage.repository import SqliteRepository


def load_settings(db_override: str | None = None) -> AppSettings:
    settings = AppSettings.from_env()
    if db_override:
        settings = settings.with_db(db_override)
    return settings


class AppContext(CoreAppContext):
    def __init__(self, settings: AppSettings, *, clock: Clock | None = None) -> None:
        super().__init__(
            replace(settings, scheduler_enabled=False),
            migrations=MIGRATIONS,
            repo_factory=AppRepository,
            engine_factory=lambda repo, audit, settings, clock: AppEngine(repo, audit, clock),
            actor_resolver=self._resolve_actor,
            on_account_created=self._on_account_created,
            clock=clock,
        )

    def _resolve_actor(self, account: Account) -> Actor:
        with self.db.read() as connection:
            profile = SqliteRepository(connection).get_profile(account.id)
        if profile is None:
            return Actor(id=account.id, role="unassigned", display_name=account.id)
        return Actor(id=account.id, role=profile.role, display_name=profile.display_name)

    def _on_account_created(self, connection: Connection, account: Account) -> None:
        timestamp = account.created_at or self.clock.now()
        SqliteRepository(connection).save_profile(
            AccountProfile(account.id, Role.ADMIN, "系统管理员"), now=timestamp
        )

    def create_account(
        self,
        account_id: str,
        password: str,
        *,
        role: Role | str = Role.STUDENT,
        display_name: str = "",
        must_change_password: bool = False,
        now: datetime | None = None,
    ) -> Account:
        account_role = Role(role)
        timestamp = now or self.clock.now()
        with self.db.transaction() as connection:
            account = create_kernel_account(
                connection, account_id, password, must_change_password=must_change_password, now=timestamp
            )
            SqliteRepository(connection).save_profile(
                AccountProfile(account.id, account_role, display_name or account.id), now=timestamp
            )
        return account


def build_context(settings: AppSettings | None = None) -> AppContext:
    return AppContext(settings or load_settings())
