"""Course document lifecycle use cases (stage 4).

状态机（ST-02）：uploaded → processing → pending_review → published | rejected；
process_failed 可重试回 pending_review/published 流程；published 可下架为 offline；
过期资料（``retention_until`` 到期）由管理员清理。所有写操作经审计入口记录。
"""

from __future__ import annotations

from dataclasses import replace
from datetime import datetime, timedelta
from typing import Any

from ....core.errors import Conflict, NotFound, ValidationFailed
from ....core.types import Result
from ..content import Document, DocumentStatus, fmt_ts
from ..rules import (
    RETENTION_DAYS,
    can_read_document,
    chunk_text,
    document_action_error,
    document_upload_error,
)
from .access import (
    is_manager,
    require_admin,
    require_course,
    require_manager,
    require_profile,
    require_visible_course,
)


def document_summary(document: Document) -> dict[str, Any]:
    return {
        "id": document.id,
        "course_id": document.course_id,
        "title": document.title,
        "doc_type": document.doc_type,
        "status": document.status.value,
        "char_count": document.char_count,
        "uploader_id": document.uploader_id,
        "reason": document.reason,
        "retention_until": fmt_ts(document.retention_until),
        "created_at": fmt_ts(document.created_at),
        "updated_at": fmt_ts(document.updated_at),
        "published_at": fmt_ts(document.published_at) if document.published_at else None,
    }


class DocumentEngine:
    repository: Any
    audit: Any
    clock: Any

    # ------------------------------------------------------------------
    # 读取
    # ------------------------------------------------------------------
    def list_documents(self, account_id: str, course_id: int) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        course = require_course(self.repository, course_id)
        require_visible_course(self.repository, account_id, profile, course)
        manager = is_manager(self.repository, account_id, profile, course)
        documents = [
            document
            for document in self.repository.list_documents(course_id)
            if can_read_document(document.status, manager)
        ]
        return {"documents": [document_summary(d) for d in documents], "can_manage": manager}

    def get_document(self, account_id: str, document_id: int) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        document = self.repository.get_document(document_id)
        if document is None:
            raise NotFound("Document not found")
        course = require_course(self.repository, document.course_id)
        require_visible_course(self.repository, account_id, profile, course)
        manager = is_manager(self.repository, account_id, profile, course)
        if not can_read_document(document.status, manager):
            # 不向无权限的调用方暴露未发布资料是否存在。
            raise NotFound("Document not found")
        summary = document_summary(document)
        summary["content"] = document.content
        summary["chunk_count"] = self.repository.count_chunks(document.id)
        summary["can_manage"] = manager
        return summary

    # ------------------------------------------------------------------
    # 上传与处理
    # ------------------------------------------------------------------
    def create_document(
        self,
        account_id: str,
        *,
        course_id: int,
        title: str,
        doc_type: str,
        content: str,
        now: datetime | None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        course = require_course(self.repository, course_id)
        require_manager(self.repository, account_id, profile, course)
        error = document_upload_error(title=title, doc_type=doc_type, content=content)
        if error:
            raise ValidationFailed(error, rule="BR-14")
        timestamp = now or self.clock.now()
        chunks = chunk_text(content)
        status = DocumentStatus.PENDING_REVIEW if chunks else DocumentStatus.PROCESS_FAILED
        document = Document(
            id=0,
            course_id=course_id,
            title=title.strip(),
            doc_type=doc_type,
            status=status,
            content=content,
            char_count=len(content),
            uploader_id=account_id,
            reason="",
            retention_until=timestamp + timedelta(days=RETENTION_DAYS),
            created_at=timestamp,
            updated_at=timestamp,
            published_at=None,
        )
        document_id = self.repository.insert_document(document)
        for index, text in enumerate(chunks):
            self.repository.insert_chunk(document_id, index, text, len(text))
        saved = replace(document, id=document_id)
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="document.upload",
            target_type="document",
            target_id=str(document_id),
            details={"course_id": course_id, "chunks": len(chunks), "status": status.value},
            after=document_summary(saved),
            ip=ip,
            now=timestamp,
        )
        summary = document_summary(saved)
        summary["chunk_count"] = len(chunks)
        return summary

    def retry_document(
        self,
        account_id: str,
        *,
        document_id: int,
        now: datetime | None,
        ip: str = "",
    ) -> Result:
        profile, document = self._load_for_manager(account_id, document_id)
        error = document_action_error(document.status, "retry")
        if error:
            raise Conflict(error, rule="ST-02")
        timestamp = now or self.clock.now()
        chunks = chunk_text(document.content)
        self.repository.delete_chunks(document.id)
        for index, text in enumerate(chunks):
            self.repository.insert_chunk(document.id, index, text, len(text))
        if not chunks:
            saved = replace(
                document, status=DocumentStatus.PROCESS_FAILED, updated_at=timestamp
            )
            self.repository.update_document(saved)
            self.audit.write(
                actor_id=account_id,
                actor_role=profile.role.value,
                action="document.retry",
                target_type="document",
                target_id=str(document.id),
                result="failed",
                details={"chunks": 0},
                ip=ip,
                now=timestamp,
            )
            return Result.failure(
                "Document content could not be split into chunks",
                code="PROCESS_FAILED",
                rule="BR-14",
                status_code=422,
            )
        saved = replace(document, status=DocumentStatus.PENDING_REVIEW, updated_at=timestamp)
        self.repository.update_document(saved)
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="document.retry",
            target_type="document",
            target_id=str(document.id),
            details={"chunks": len(chunks), "status": saved.status.value},
            ip=ip,
            now=timestamp,
        )
        summary = document_summary(saved)
        summary["chunk_count"] = len(chunks)
        return Result.success(summary, "Document re-processed")

    # ------------------------------------------------------------------
    # 审核与下架
    # ------------------------------------------------------------------
    def review_document(
        self,
        account_id: str,
        *,
        document_id: int,
        decision: str,
        reason: str = "",
        now: datetime | None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile, document = self._load_for_manager(account_id, document_id)
        if decision not in {"approve", "reject"}:
            raise ValidationFailed("Review decision must be approve or reject")
        error = document_action_error(
            document.status, "approve" if decision == "approve" else "reject"
        )
        if error:
            raise Conflict(error, rule="ST-02")
        timestamp = now or self.clock.now()
        cleaned_reason = str(reason or "").strip()
        if decision == "reject":
            if not cleaned_reason:
                raise ValidationFailed("A rejection reason is required", rule="BR-18")
            if len(cleaned_reason) > 200:
                raise ValidationFailed("Reason must be at most 200 characters", rule="BR-18")
            saved = replace(
                document,
                status=DocumentStatus.REJECTED,
                reason=cleaned_reason,
                updated_at=timestamp,
            )
        else:
            saved = replace(
                document,
                status=DocumentStatus.PUBLISHED,
                reason="",
                updated_at=timestamp,
                published_at=timestamp,
            )
        self.repository.update_document(saved)
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="document.review",
            target_type="document",
            target_id=str(document.id),
            details={"decision": decision, "reason": cleaned_reason},
            before={"status": document.status.value},
            after={"status": saved.status.value},
            ip=ip,
            now=timestamp,
        )
        return document_summary(saved)

    def offline_document(
        self,
        account_id: str,
        *,
        document_id: int,
        reason: str,
        now: datetime | None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile, document = self._load_for_manager(account_id, document_id)
        error = document_action_error(document.status, "offline")
        if error:
            raise Conflict(error, rule="ST-02")
        cleaned_reason = str(reason or "").strip()
        if not cleaned_reason:
            raise ValidationFailed("An offline reason is required", rule="BR-18")
        if len(cleaned_reason) > 200:
            raise ValidationFailed("Reason must be at most 200 characters", rule="BR-18")
        timestamp = now or self.clock.now()
        saved = replace(
            document,
            status=DocumentStatus.OFFLINE,
            reason=cleaned_reason,
            updated_at=timestamp,
        )
        self.repository.update_document(saved)
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="document.offline",
            target_type="document",
            target_id=str(document.id),
            details={"reason": cleaned_reason},
            before={"status": document.status.value},
            after={"status": saved.status.value},
            ip=ip,
            now=timestamp,
        )
        return document_summary(saved)

    # ------------------------------------------------------------------
    # 留存清理
    # ------------------------------------------------------------------
    def purge_expired_documents(
        self,
        account_id: str,
        *,
        now: datetime | None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        require_admin(profile)
        timestamp = now or self.clock.now()
        document_ids = self.repository.list_expired_document_ids(timestamp)
        for document_id in document_ids:
            self.repository.delete_document(document_id)
            self.audit.write(
                actor_id=account_id,
                actor_role=profile.role.value,
                action="document.purge",
                target_type="document",
                target_id=str(document_id),
                details={"reason": "retention_expired"},
                ip=ip,
                now=timestamp,
            )
        return {"deleted": len(document_ids), "document_ids": document_ids}

    # ------------------------------------------------------------------
    # 内部工具
    # ------------------------------------------------------------------
    def _load_for_manager(self, account_id: str, document_id: int) -> tuple[Any, Document]:
        profile = require_profile(self.repository, account_id)
        document = self.repository.get_document(document_id)
        if document is None:
            raise NotFound("Document not found")
        course = require_course(self.repository, document.course_id)
        require_manager(self.repository, account_id, profile, course)
        return profile, document
