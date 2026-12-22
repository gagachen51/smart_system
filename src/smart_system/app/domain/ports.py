"""跨模块端口协议与默认空适配器。

Phase 0 已冻结：并行开发阶段禁止各分支擅自修改本文件中的方法签名。
如需变更契约，先提协调 PR 并同步更新 docs/tasks/ 下 4 份任务书与 ADR。
"""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any, Protocol

from ...core.types import Clock
from .models import AccountProfile, Course, Role

logger = logging.getLogger(__name__)


class CourseRepository(Protocol):
    def get_profile(self, account_id: str) -> AccountProfile | None: ...

    def list_courses(self) -> list[Course]: ...

    def member_course_ids(self, account_id: str, relation: Role) -> set[int]: ...


class RetrievalIndexPort(Protocol):
    """检索索引维护协议；TASK-02 提供真实适配器，P0 使用空实现。"""

    def upsert_document(self, doc_id: int, chunks: list[dict]) -> None:
        """资料发布或纠错修订后重建该资料的索引切片。"""
        ...

    def delete_document(self, doc_id: int) -> None:
        """整份资料下架后删除该资料的索引切片。"""
        ...

    def invalidate_bm25(self, course_id: int) -> None:
        """标记课程 BM25 索引失效，下次查询前按课程重建。"""
        ...


class AuditPort(Protocol):
    """审计写入协议；签名与 ``smart_system.core.audit.AuditWriter.write`` 对齐。"""

    def write(
        self,
        *,
        actor_id: str,
        actor_role: str,
        action: str,
        target_type: str,
        target_id: str,
        result: str = "success",
        details: dict[str, Any] | None = None,
        before: dict[str, Any] | None = None,
        after: dict[str, Any] | None = None,
        ip: str = "",
        now: datetime | None = None,
        clock: Clock | None = None,
        event_id: str | None = None,
    ) -> str: ...


class NotificationPort(Protocol):
    """通知协议；P0 只写应用日志，禁止写数据库 ``notifications`` 表。"""

    def notify_offline(self, user_id: int, content: str) -> None: ...

    def notify_correction(self, user_id: int, content: str) -> None: ...


class FaqReadPort(Protocol):
    """FAQ 命中读取协议；TASK-04 提供真实实现，TASK-02 在问答前调用。"""

    def match_enabled_faq(self, course_id: int, question: str) -> dict | None: ...


class CorrectionClosePort(Protocol):
    """资料下架时关闭纠错单的协议；TASK-02 提供真实实现，TASK-01 在下架事务内调用。"""

    def close_by_document_offline(self, conn_or_ctx: Any, doc_id: int, actor: Any) -> int: ...


class NullRetrievalIndexAdapter:
    """P0 空实现：TASK-02 合入前保持检索索引写入可安全跳过。"""

    def upsert_document(self, doc_id: int, chunks: list[dict]) -> None:
        logger.info("retrieval_index_stub.upsert_document doc_id=%s chunks=%s", doc_id, len(chunks))

    def delete_document(self, doc_id: int) -> None:
        logger.info("retrieval_index_stub.delete_document doc_id=%s", doc_id)

    def invalidate_bm25(self, course_id: int) -> None:
        logger.info("retrieval_index_stub.invalidate_bm25 course_id=%s", course_id)


class NullAuditAdapter:
    """P0 空审计实现；生产装配使用 core.audit.AuditWriter（已符合 AuditPort）。"""

    def write(
        self,
        *,
        actor_id: str,
        actor_role: str,
        action: str,
        target_type: str,
        target_id: str,
        result: str = "success",
        details: dict[str, Any] | None = None,
        before: dict[str, Any] | None = None,
        after: dict[str, Any] | None = None,
        ip: str = "",
        now: datetime | None = None,
        clock: Clock | None = None,
        event_id: str | None = None,
    ) -> str:
        logger.info(
            "audit_stub.write actor=%s action=%s target=%s/%s result=%s",
            actor_id,
            action,
            target_type,
            target_id,
            result,
        )
        return ""


class NullNotificationAdapter:
    """P0 默认通知实现：只写应用日志，绝不访问数据库表。"""

    def notify_offline(self, user_id: int, content: str) -> None:
        logger.info("notification_stub.offline user_id=%s content=%s", user_id, content)

    def notify_correction(self, user_id: int, content: str) -> None:
        logger.info("notification_stub.correction user_id=%s content=%s", user_id, content)


class NullFaqReadAdapter:
    """P0 空 FAQ 读取实现：始终未命中。"""

    def match_enabled_faq(self, course_id: int, question: str) -> dict | None:
        logger.debug("faq_reader_stub.miss course_id=%s question_len=%s", course_id, len(question))
        return None


class NullCorrectionCloseAdapter:
    """P0 空纠错关闭实现：不修改任何纠错单。"""

    def close_by_document_offline(self, conn_or_ctx: Any, doc_id: int, actor: Any) -> int:
        logger.info("correction_closer_stub.close_by_document_offline doc_id=%s", doc_id)
        return 0


__all__ = [
    "CourseRepository",
    "RetrievalIndexPort",
    "AuditPort",
    "NotificationPort",
    "FaqReadPort",
    "CorrectionClosePort",
    "NullRetrievalIndexAdapter",
    "NullAuditAdapter",
    "NullNotificationAdapter",
    "NullFaqReadAdapter",
    "NullCorrectionCloseAdapter",
]
