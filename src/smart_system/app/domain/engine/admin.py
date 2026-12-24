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

    # ------------------------------------------------------------------
    # Platform default retrieval models (free embedding / rerank)
    # ------------------------------------------------------------------
    PLATFORM_PRESETS: dict[str, dict[str, Any]] = {
        "embedding": {
            "name": "平台默认向量 · BGE-M3",
            "base_url": "https://api.siliconflow.cn/v1",
            "model": "BAAI/bge-m3",
            "provider_type": "openai_compatible",
            "note": "硅基流动免费向量模型；完成实名认证后创建 API Key 即可。用户未配置个人向量模型时自动使用。",
        },
        "rerank": {
            "name": "平台默认重排 · BGE-Reranker",
            "base_url": "https://api.siliconflow.cn/v1",
            "model": "BAAI/bge-reranker-v2-m3",
            "provider_type": "rerank_http",
            "note": "硅基流动免费重排模型；可选增强，按问题相关性精排召回结果。用户个人重排配置优先。",
        },
    }

    def _platform_dict(self, row: Any) -> dict[str, Any]:
        key_plain = self.crypto.decrypt(row["api_key_enc"]) if self.crypto and row["api_key_enc"] else ""
        try:
            extra = json.loads(row["extra_json"] or "{}")
        except ValueError:
            extra = {}
        return {
            "kind": row["kind"],
            "name": row["name"],
            "provider_type": row["provider_type"],
            "base_url": row["base_url"],
            "model": row["model"],
            "extra": extra if isinstance(extra, dict) else {},
            "enabled": bool(row["enabled"]),
            "has_api_key": bool(row["api_key_enc"]),
            "api_key_hint": self.crypto.mask(key_plain) if self.crypto else "",
            "updated_at": row["updated_at"],
            "source": "platform",
        }

    def admin_platform_providers(self, actor_id: str) -> dict[str, Any]:
        """Platform-provided retrieval defaults shown in the ops console."""
        self._admin_profile(actor_id)
        providers: dict[str, Any] = {}
        for kind in ("embedding", "rerank"):
            row = self.repository.get_platform_provider(kind)
            providers[kind] = self._platform_dict(row) if row is not None else None
        return {"providers": providers, "presets": self.PLATFORM_PRESETS}

    def admin_save_platform_provider(
        self,
        actor_id: str,
        kind: str,
        payload: dict[str, Any],
        *,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        actor = self._admin_profile(actor_id)
        if kind not in {"embedding", "rerank"}:
            raise ValidationFailed(
                "平台默认仅支持向量模型（embedding）与重排模型（rerank）；对话模型由用户自行接入"
            )
        existing = self.repository.get_platform_provider(kind)
        name = str(payload.get("name") or "").strip()
        base_url = str(payload.get("base_url") or "").strip().rstrip("/")
        model = str(payload.get("model") or "").strip()
        if not name or len(name) > 60:
            raise ValidationFailed("服务名称需为 1-60 个字符")
        if not base_url.startswith(("http://", "https://")):
            raise ValidationFailed("接口地址需以 http:// 或 https:// 开头")
        if not model:
            raise ValidationFailed("模型名不能为空")
        provider_type = str(
            payload.get("provider_type")
            or (existing["provider_type"] if existing is not None else None)
            or ("rerank_http" if kind == "rerank" else "openai_compatible")
        )
        if provider_type not in {"openai_compatible", "rerank_http"}:
            raise ValidationFailed("不支持的服务协议类型")
        extra = payload.get("extra") or {}
        if not isinstance(extra, dict):
            raise ValidationFailed("extra 必须是对象")
        key_input = str(payload.get("api_key") or "").strip()
        if key_input:
            encrypted = self.crypto.encrypt(key_input)
        else:
            encrypted = existing["api_key_enc"] if existing is not None else ""
        enabled = bool(payload.get("enabled", True))
        timestamp = now or self.clock.now()
        row = self.repository.upsert_platform_provider(
            kind,
            name=name,
            provider_type=provider_type,
            base_url=base_url,
            api_key_enc=encrypted,
            model=model,
            extra_json=json.dumps(extra, ensure_ascii=False),
            enabled=enabled,
            now=timestamp,
        )
        self.audit.write(
            actor_id=actor_id,
            actor_role=actor.role.value,
            action="platform_provider.update",
            target_type="platform_provider",
            target_id=kind,
            details={
                "kind": kind,
                "name": name,
                "model": model,
                "base_url": base_url,
                "enabled": enabled,
                "key_updated": bool(key_input),
            },
            ip=ip,
            now=timestamp,
        )
        return self._platform_dict(row)

    def admin_test_platform_provider(self, actor_id: str, kind: str) -> dict[str, Any]:
        self._admin_profile(actor_id)
        if kind not in {"embedding", "rerank"}:
            raise ValidationFailed("仅支持测试向量模型或重排模型")
        runtime = self._platform_provider_runtime(kind)
        if runtime is None:
            raise NotFound("尚未配置该类型的平台默认模型")
        return self.gateway.test(runtime)

    def admin_delete_platform_provider(
        self,
        actor_id: str,
        kind: str,
        *,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        actor = self._admin_profile(actor_id)
        if kind not in {"embedding", "rerank"}:
            raise ValidationFailed("仅支持移除向量模型或重排模型")
        deleted = self.repository.delete_platform_provider(kind)
        self.audit.write(
            actor_id=actor_id,
            actor_role=actor.role.value,
            action="platform_provider.delete",
            target_type="platform_provider",
            target_id=kind,
            details={"deleted": deleted},
            ip=ip,
            now=now or self.clock.now(),
        )
        return {"kind": kind, "deleted": deleted}
