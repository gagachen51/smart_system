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
from ..integrations.crypto import SecretBox
from ..integrations.vector_store import QdrantVectorStore
from .model_gateway import ModelGateway
from ..domain.models import AccountProfile, Role
from ..domain.ports import (
    AuditPort,
    CorrectionClosePort,
    FaqReadPort,
    NotificationPort,
    NullCorrectionCloseAdapter,
    NullFaqReadAdapter,
    NullNotificationAdapter,
    NullRetrievalIndexAdapter,
    RetrievalIndexPort,
)
from ..storage.content_repository import AppRepository
from ..storage.migrations import MIGRATIONS
from ..storage.repository import SqliteRepository
from .startup import recover_interrupted_documents


def load_settings(db_override: str | None = None) -> AppSettings:
    settings = AppSettings.from_env()
    if db_override:
        settings = settings.with_db(db_override)
    return settings


class AppContext(CoreAppContext):
    def __init__(self, settings: AppSettings, *, clock: Clock | None = None) -> None:
        # Phase 0 frozen slots（各分支合入时只替换自己负责的属性赋值，不改其它行）：
        # - retrieval_index: TASK-02 合入真实 Chroma/BM25 适配器
        # - notifications:   P0 保持 NullNotificationAdapter（只写日志，不写数据库表）
        # - faq_reader:      TASK-04 合入 FAQ 仓储适配器
        # - correction_closer: TASK-02 合入纠错关闭适配器
        # - audit:           由 core.audit.AuditWriter 实现 AuditPort，已统一注入 engine.audit
        self.retrieval_index: RetrievalIndexPort = NullRetrievalIndexAdapter()
        self.notifications: NotificationPort = NullNotificationAdapter()
        self.faq_reader: FaqReadPort = NullFaqReadAdapter()
        self.correction_closer: CorrectionClosePort = NullCorrectionCloseAdapter()
        self.crypto = SecretBox(settings.secret_key)
        self.gateway = ModelGateway(settings.model_timeout_seconds)
        self.vector_store = QdrantVectorStore(
            path=settings.qdrant_path, url=settings.qdrant_url, api_key=settings.qdrant_api_key
        )
        super().__init__(
            replace(settings, scheduler_enabled=False),
            migrations=MIGRATIONS,
            repo_factory=AppRepository,
            engine_factory=self._build_engine,
            actor_resolver=self._resolve_actor,
            on_account_created=self._on_account_created,
            clock=clock,
        )

    def initialize(self) -> list[tuple[str, int]]:
        applied = super().initialize()
        recover_interrupted_documents(self)
        return applied

    def _build_engine(self, repo, audit: AuditPort, settings, clock) -> AppEngine:
        engine = AppEngine(repo, audit, clock)
        engine.retrieval_index = self.retrieval_index
        engine.notifications = self.notifications
        engine.faq_reader = self.faq_reader
        engine.correction_closer = self.correction_closer
        engine.gateway = self.gateway
        engine.vector_store = self.vector_store
        engine.crypto = self.crypto
        engine.settings = settings
        return engine

    def stop_background_jobs(self) -> None:
        super().stop_background_jobs()
        vector_store = getattr(self, "vector_store", None)
        if vector_store is not None:
            vector_store.close()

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
