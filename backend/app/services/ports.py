"""跨模块冻结协议（main 分支共享基线）。

TASK-01/02/04 必须从这里导入协议，禁止各自重新定义同名 Protocol：

- RetrievalIndexPort：资料发布/下架/纠错后的索引维护；
- AuditPort：全局审计写入；
- NotificationPort：通知适配器；P0 使用 NullNotificationAdapter（只写日志，不写表）。

真实实现：
- RetrievalIndexPort -> TASK-02 backend/app/integrations/chroma.py / bm25.py
- AuditPort -> TASK-04 backend/app/services/audit_service.py
- NotificationPort -> TASK-04 的 P1 数据库适配器；P0 保持 NullNotificationAdapter
"""

from __future__ import annotations

import logging
from typing import Protocol

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


class RetrievalIndexPort(Protocol):
    """检索索引维护协议（由 TASK-02 实现）。"""

    def upsert_document(self, doc_id: int) -> None:
        """资料发布/纠错修订后，重建该资料的 Chroma 向量。"""
        ...

    def delete_document(self, doc_id: int) -> None:
        """整份资料下架后，删除该资料在 Chroma 中的全部向量。"""
        ...

    def invalidate_bm25(self, course_id: int) -> None:
        """标记课程 BM25 索引失效，下次查询前按课程轻量重建。"""
        ...


class AuditPort(Protocol):
    """审计写入协议（由 TASK-04 实现真实 AuditService）。"""

    def write(
        self,
        db: Session,
        actor_id: int | None,
        actor_role: str,
        action: str,
        target_type: str,
        target_id: str,
        before: dict | None = None,
        after: dict | None = None,
        ip: str = "",
    ) -> None:
        """在业务事务内写 audit_logs；业务模块不得直接写表。"""
        ...


class NotificationPort(Protocol):
    """通知协议（P0 使用空适配器；P1 可选数据库适配器）。"""

    def notify_offline(self, user_id: int, content: str) -> None:
        """资料下架影响收藏/纠错时通知学生。"""
        ...

    def notify_correction(self, user_id: int, content: str) -> None:
        """纠错处理结果通知学生。"""
        ...


class NullRetrievalIndexAdapter:
    """安全桩：用于 D1 无 TASK-02 实现时保持导入与测试可运行。"""

    def upsert_document(self, doc_id: int) -> None:
        logger.info("retrieval_index_stub.upsert_document doc_id=%s", doc_id)

    def delete_document(self, doc_id: int) -> None:
        logger.info("retrieval_index_stub.delete_document doc_id=%s", doc_id)

    def invalidate_bm25(self, course_id: int) -> None:
        logger.info("retrieval_index_stub.invalidate_bm25 course_id=%s", course_id)


class NullAuditAdapter:
    """安全桩：用于 D1 无 TASK-04 AuditService 时保持导入与测试可运行。"""

    def write(
        self,
        db: Session,
        actor_id: int | None,
        actor_role: str,
        action: str,
        target_type: str,
        target_id: str,
        before: dict | None = None,
        after: dict | None = None,
        ip: str = "",
    ) -> None:
        logger.info(
            "audit_stub.write actor=%s role=%s action=%s target=%s/%s ip=%s",
            actor_id,
            actor_role,
            action,
            target_type,
            target_id,
            ip,
        )


class NullNotificationAdapter:
    """P0 默认通知实现：只写日志，绝不写 notifications 表。"""

    def notify_offline(self, user_id: int, content: str) -> None:
        logger.info("notification_stub.offline user_id=%s content=%s", user_id, content)

    def notify_correction(self, user_id: int, content: str) -> None:
        logger.info("notification_stub.correction user_id=%s content=%s", user_id, content)


__all__ = [
    "RetrievalIndexPort",
    "AuditPort",
    "NotificationPort",
    "NullRetrievalIndexAdapter",
    "NullAuditAdapter",
    "NullNotificationAdapter",
]
