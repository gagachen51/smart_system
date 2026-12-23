"""Operations console use cases (administrator-only).

管理员在本系统里不是"教务主任"，只承担平台运维与内容合规职责：
查看平台概览、处置账号（停用/启用/重置密码）、维护官方课程、查看审计日志。
普通学生/教师的课程、资料、Agent、模型配置全部自助，不经过这里。
"""

from __future__ import annotations

import json
from datetime import datetime
from typing import Any
from urllib.parse import urlsplit

from ....core.auth.service import get_account as get_kernel_account
from ....core.auth.service import normalize_account_id
from ....core.errors import NotFound, ValidationFailed
from ....core.security import generate_initial_password, hash_password
from ..content import fmt_ts
from .access import require_admin, require_profile


class AdminEngine:
    repository: Any
    audit: Any
    clock: Any

    def _admin_profile(self, actor_id: str):
        profile = require_profile(self.repository, actor_id)
        require_admin(profile)
        return profile

    # ------------------------------------------------------------------
    # Overview
    # ------------------------------------------------------------------
    @staticmethod
    def _audit_dict(row: Any) -> dict[str, Any]:
        details: Any = None
        raw = row["details_json"] if "details_json" in row.keys() else None
        if raw:
            try:
                details = json.loads(raw)
            except ValueError:
                details = None
        return {
            "id": row["id"],
            "actor_id": row["actor_id"],
            "actor_role": row["actor_role"],
            "action": row["action"],
            "target_type": row["target_type"],
            "target_id": row["target_id"],
            "result": row["result"],
            "details": details,
            "ip": row["ip"],
            "created_at": row["created_at"],
        }

    def admin_overview(self, actor_id: str) -> dict[str, Any]:
        self._admin_profile(actor_id)
        counts = self.repository.admin_overview_counts()
        recent = self.repository.admin_audit_events(limit=6)
        return {
            "counts": counts,
            "recent_audit": [self._audit_dict(row) for row in recent],
            "generated_at": fmt_ts(self.clock.now() if self.clock else datetime.now()),
        }

    # ------------------------------------------------------------------
    # Accounts
    # ------------------------------------------------------------------
    def admin_list_accounts(self, actor_id: str) -> list[dict[str, Any]]:
        self._admin_profile(actor_id)
        rows = self.repository.admin_accounts_with_activity()
        return [
            {
                "account_id": row["account_id"],
                "role": row["role"] or "unassigned",
                "display_name": row["display_name"] or row["account_id"],
                "status": row["status"],
                "must_change_password": bool(row["mcp"]),
                "created_at": row["created_at"],
                "updated_at": row["updated_at"],
                "workspaces": int(row["workspaces"]),
                "conversations": int(row["conversations"]),
                "messages": int(row["messages"]),
                "custom_courses": int(row["custom_courses"]),
            }
            for row in rows
        ]

    def admin_set_account_status(
        self,
        actor_id: str,
        target_account: str,
        status: str,
        *,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        actor = self._admin_profile(actor_id)
        if status not in {"active", "disabled"}:
            raise ValidationFailed("Account status must be active or disabled")
        normalized = normalize_account_id(target_account)
        account = get_kernel_account(self.repository.connection, normalized)
        if account is None:
            raise NotFound("账号不存在")
        if normalized == actor_id and status == "disabled":
            raise ValidationFailed("不能停用当前登录中的管理员账号")
        timestamp = now or self.clock.now()
        self.repository.connection.execute(
            "UPDATE core_accounts SET status = ?, updated_at = ? WHERE id = ?",
            (status, fmt_ts(timestamp), normalized),
        )
        if status == "disabled":
            self.repository.connection.execute(
                "DELETE FROM core_sessions WHERE account_id = ?", (normalized,)
            )
        self.audit.write(
            actor_id=actor_id,
            actor_role=actor.role.value,
            action="account.enable" if status == "active" else "account.disable",
            target_type="account",
            target_id=normalized,
            details={"status": status},
            ip=ip,
            now=timestamp,
        )
        return {"account_id": normalized, "status": status}

    def admin_reset_account_password(
        self,
        actor_id: str,
        target_account: str,
        *,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        actor = self._admin_profile(actor_id)
        normalized = normalize_account_id(target_account)
        account = get_kernel_account(self.repository.connection, normalized)
        if account is None:
            raise NotFound("账号不存在")
        timestamp = now or self.clock.now()
        temporary = generate_initial_password(20)
        self.repository.connection.execute(
            """
            UPDATE core_accounts
            SET password_hash = ?, must_change_password = 1, updated_at = ?
            WHERE id = ?
            """,
            (hash_password(temporary), fmt_ts(timestamp), normalized),
        )
        self.repository.connection.execute(
            "DELETE FROM core_sessions WHERE account_id = ?", (normalized,)
        )
        self.audit.write(
            actor_id=actor_id,
            actor_role=actor.role.value,
            action="account.reset_password",
            target_type="account",
            target_id=normalized,
            details={"must_change_password": True},
            ip=ip,
            now=timestamp,
        )
        return {
            "account_id": normalized,
            "temporary_password": temporary,
            "must_change_password": True,
            "self": normalized == actor_id,
        }

    # ------------------------------------------------------------------
    # Audit log
    # ------------------------------------------------------------------
    def admin_audit_logs(
        self, actor_id: str, *, limit: int = 60, query: str = ""
    ) -> list[dict[str, Any]]:
        self._admin_profile(actor_id)
        bounded = max(1, min(int(limit), 200))
        rows = self.repository.admin_audit_events(limit=bounded, query=query)
        return [self._audit_dict(row) for row in rows]

    # ------------------------------------------------------------------
    # Knowledge base, model providers and system snapshot (read-only ops)
    # ------------------------------------------------------------------
    @staticmethod
    def _safe_url(value: str) -> str:
        text = str(value or "").strip()
        if not text:
            return ""
        try:
            parts = urlsplit(text)
        except ValueError:
            return ""
        if not parts.scheme or not parts.hostname:
            return ""
        host = parts.hostname
        if ":" in host and not host.startswith("["):
            host = f"[{host}]"
        port = f":{parts.port}" if parts.port else ""
        path = parts.path.rstrip("/")
        return f"{parts.scheme}://{host}{port}{path}"

    def admin_knowledge(self, actor_id: str) -> dict[str, Any]:
        """Read-only view of the knowledge corpus and vector index coverage."""
        self._admin_profile(actor_id)
        return self.repository.admin_knowledge_snapshot()

    def admin_models(self, actor_id: str) -> dict[str, Any]:
        """Aggregate model provider usage without exposing API keys."""
        self._admin_profile(actor_id)
        snapshot = self.repository.admin_models_snapshot()
        for provider in snapshot["providers"]:
            provider["base_url"] = self._safe_url(provider["base_url"])
        return snapshot

    def admin_system(self, actor_id: str) -> dict[str, Any]:
        """Runtime snapshot for operations: environment, DB, vector store, retrieval."""
        self._admin_profile(actor_id)
        snapshot = self.repository.admin_system_snapshot()
        settings = self.settings
        qdrant_url = getattr(settings, "qdrant_url", "") if settings is not None else ""
        qdrant_path = getattr(settings, "qdrant_path", "") if settings is not None else ""
        return {
            "env": getattr(settings, "env", "") if settings is not None else "",
            "db": {
                "size_bytes": snapshot["db_size_bytes"],
                "journal_mode": snapshot["journal_mode"],
                "schema_versions": snapshot["schema_versions"],
            },
            "vector_store": {
                "mode": "remote" if qdrant_url else "embedded",
                "location": self._safe_url(qdrant_url) if qdrant_url else str(qdrant_path),
            },
            "retrieval": {
                "top_k": getattr(settings, "retrieval_top_k", None) if settings is not None else None,
                "candidates": getattr(settings, "retrieval_candidates", None) if settings is not None else None,
                "rerank_enabled": bool(getattr(settings, "rerank_enabled", False)) if settings is not None else False,
                "model_timeout_seconds": getattr(settings, "model_timeout_seconds", None) if settings is not None else None,
            },
        }
