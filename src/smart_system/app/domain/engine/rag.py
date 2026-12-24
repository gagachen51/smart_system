"""Agent workspace, model provider, timetable and RAG use cases (app v4)."""

from __future__ import annotations

import json
from datetime import date, datetime, timedelta
from typing import Any

from ....core.errors import Forbidden, NotFound, ValidationFailed
from ..content import fmt_ts
from ..models import Role
from ..rag.academic import (
    answer_schedule_info,
    default_bell_settings,
    generate_bell_periods,
    parse_hhmm,
    resolve_target,
    term_week_info,
    week_matches,
)
from ..rag.assignment import is_assignment_generate_intent, is_assignment_grade_intent
from ..rag.hybrid import apply_rerank, hybrid_retrieve
from ..rag.lecture import is_lecture_intent
from ..rag.prompt import (
    REFUSAL_TEXT,
    build_extractive_answer,
    build_rag_messages,
    snippet,
)
from ..rag.timetable import (
    filter_day_entries,
    format_timetable_answer,
    format_week_answer,
    is_timetable_question,
)
from ..rules import can_discover_course, can_view_course, chunk_text
from .access import require_profile

MAX_PROVIDER_NAME = 60
MAX_WORKSPACE_NAME = 60
MAX_NOTE_CHARS = 60_000
MAX_MESSAGE_CHARS = 2_000
MAX_TIMETABLE_NAME = 80
MAX_TERM_NAME = 40
MAX_BELL_NAME = 40
MAX_CUSTOM_COURSE_NAME = 60
MAX_CUSTOM_COURSE_SHORT = 40
MAX_CUSTOM_COURSE_DESC = 300
MAX_CUSTOM_COURSE_CHARS = 100_000
MAX_ATTACHMENTS_PER_CONVERSATION = 12
MAX_ATTACHMENT_CHUNKS = 400
CURRENT_TOUR_VERSION = 1
PROVIDER_KINDS = {"chat", "embedding", "rerank"}
PROVIDER_TYPES = {"openai_compatible", "rerank_http"}


def _parse_extra(raw: str | None) -> dict[str, Any]:
    try:
        value = json.loads(raw or "{}")
    except (TypeError, ValueError):
        return {}
    return value if isinstance(value, dict) else {}


class RagEngine:
    repository: Any
    audit: Any
    clock: Any
    gateway: Any
    vector_store: Any
    crypto: Any
    settings: Any

    # ------------------------------------------------------------------
    # Access helpers
    # ------------------------------------------------------------------
    def _visible_courses(self, account_id: str) -> dict[int, Any]:
        profile = require_profile(self.repository, account_id)
        member_ids: set[int] = set()
        if profile.role != Role.ADMIN:
            member_ids = self.repository.member_course_ids(account_id, profile.role)
        result = {}
        for course in self.repository.list_courses():
            if can_view_course(profile.role, course.visibility, course.id in member_ids):
                result[int(course.id)] = course
        return result

    def _owned_workspace(self, account_id: str, workspace_id: int) -> Any:
        require_profile(self.repository, account_id)
        workspace = self.repository.get_workspace(workspace_id)
        if workspace is None or workspace["account_id"] != account_id:
            raise NotFound("Workspace not found")
        return workspace

    def _owned_conversation(self, account_id: str, conversation_id: int) -> Any:
        require_profile(self.repository, account_id)
        conversation = self.repository.get_conversation(conversation_id)
        if conversation is None or conversation["account_id"] != account_id:
            raise NotFound("Conversation not found")
        return conversation

    # ------------------------------------------------------------------
    # Model providers
    # ------------------------------------------------------------------
    def _provider_dict(self, row: Any, *, include_runtime: bool = False) -> dict[str, Any]:
        key_plain = self.crypto.decrypt(row["api_key_enc"]) if self.crypto else ""
        data = {
            "id": int(row["id"]),
            "name": row["name"],
            "kind": row["kind"],
            "provider_type": row["provider_type"],
            "base_url": row["base_url"],
            "model": row["model"],
            "extra": _parse_extra(row["extra_json"]),
            "is_default": bool(row["is_default"]),
            "has_api_key": bool(row["api_key_enc"]),
            "api_key_hint": self.crypto.mask(key_plain) if self.crypto else "",
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
            "source": "user",
        }
        if include_runtime:
            data["api_key"] = key_plain
        return data

    def _platform_provider_runtime(self, kind: str) -> dict[str, Any] | None:
        """Platform-provided free retrieval model (embedding / rerank) fallback."""
        if kind not in {"embedding", "rerank"}:
            return None
        row = self.repository.get_platform_provider(kind)
        if row is None or not row["enabled"]:
            return None
        key_plain = self.crypto.decrypt(row["api_key_enc"]) if self.crypto and row["api_key_enc"] else ""
        return {
            "id": 0,
            "name": row["name"],
            "kind": row["kind"],
            "provider_type": row["provider_type"],
            "base_url": row["base_url"],
            "model": row["model"],
            "extra": _parse_extra(row["extra_json"]),
            "is_default": True,
            "has_api_key": bool(row["api_key_enc"]),
            "api_key_hint": self.crypto.mask(key_plain) if self.crypto else "",
            "created_at": row["updated_at"],
            "updated_at": row["updated_at"],
            "source": "platform",
            "api_key": key_plain,
        }

    def list_providers(self, account_id: str) -> dict[str, Any]:
        require_profile(self.repository, account_id)
        rows = self.repository.list_providers(account_id)
        groups: dict[str, list[dict[str, Any]]] = {"chat": [], "embedding": [], "rerank": []}
        for row in rows:
            groups.setdefault(row["kind"], []).append(self._provider_dict(row))
        platform_defaults: dict[str, dict[str, Any]] = {}
        for kind in ("embedding", "rerank"):
            runtime = self._platform_provider_runtime(kind)
            if runtime is None:
                platform_defaults[kind] = {"available": False}
            else:
                platform_defaults[kind] = {
                    "available": True,
                    "name": runtime["name"],
                    "model": runtime["model"],
                }
        return {
            "providers": [self._provider_dict(row) for row in rows],
            "by_kind": groups,
            "platform_defaults": platform_defaults,
        }

    def _validate_provider_payload(self, payload: dict[str, Any], *, creating: bool) -> None:
        if creating or "name" in payload:
            name = str(payload.get("name", "")).strip()
            if not name or len(name) > MAX_PROVIDER_NAME:
                raise ValidationFailed("Provider name must be 1-60 characters")
        if creating or "kind" in payload:
            if payload.get("kind") not in PROVIDER_KINDS:
                raise ValidationFailed("Provider kind must be chat, embedding or rerank")
        if "provider_type" in payload and payload["provider_type"] not in PROVIDER_TYPES:
            raise ValidationFailed("Unsupported provider type")
        if creating or "base_url" in payload:
            base = str(payload.get("base_url", "")).strip()
            if not base.startswith(("http://", "https://")):
                raise ValidationFailed("Base URL must start with http:// or https://")
        if creating or "model" in payload:
            if not str(payload.get("model", "")).strip():
                raise ValidationFailed("Model name must not be empty")

    def create_provider(
        self, account_id: str, payload: dict[str, Any], *, now: datetime | None, ip: str = ""
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        self._validate_provider_payload(payload, creating=True)
        timestamp = now or self.clock.now()
        kind = payload["kind"]
        provider_type = payload.get("provider_type") or ("rerank_http" if kind == "rerank" else "openai_compatible")
        extra = payload.get("extra") or {}
        if not isinstance(extra, dict):
            raise ValidationFailed("extra must be an object")
        is_default = bool(payload.get("is_default"))
        existing = self.repository.list_providers(account_id)
        if not any(row["kind"] == kind for row in existing):
            is_default = True
        if is_default:
            self.repository.clear_default_providers(account_id, kind)
        provider_id = self.repository.insert_provider(
            account_id,
            name=str(payload["name"]).strip(),
            kind=kind,
            provider_type=provider_type,
            base_url=str(payload["base_url"]).strip().rstrip("/"),
            api_key_enc=self.crypto.encrypt(str(payload.get("api_key") or "").strip()),
            model=str(payload["model"]).strip(),
            extra_json=json.dumps(extra, ensure_ascii=False),
            is_default=is_default,
            now=timestamp,
        )
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="provider.create",
            target_type="model_provider",
            target_id=str(provider_id),
            details={"kind": kind, "model": payload["model"], "is_default": is_default},
            ip=ip,
            now=timestamp,
        )
        return self._provider_dict(self.repository.get_provider(provider_id))

    def update_provider(
        self,
        account_id: str,
        provider_id: int,
        payload: dict[str, Any],
        *,
        now: datetime | None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        row = self.repository.get_provider(provider_id)
        if row is None or row["owner_id"] != account_id:
            raise NotFound("Provider not found")
        self._validate_provider_payload(payload, creating=False)
        timestamp = now or self.clock.now()
        fields: dict[str, Any] = {}
        for key in ("name", "kind", "provider_type", "base_url", "model"):
            if key in payload and payload[key] is not None:
                value = str(payload[key]).strip()
                fields[key] = value.rstrip("/") if key == "base_url" else value
        if "extra" in payload:
            extra = payload["extra"] or {}
            if not isinstance(extra, dict):
                raise ValidationFailed("extra must be an object")
            fields["extra_json"] = json.dumps(extra, ensure_ascii=False)
        if payload.get("api_key"):
            fields["api_key_enc"] = self.crypto.encrypt(str(payload["api_key"]).strip())
        kind = fields.get("kind", row["kind"])
        if payload.get("is_default"):
            self.repository.clear_default_providers(account_id, kind, exclude_id=provider_id)
            fields["is_default"] = True
        self.repository.update_provider(provider_id, fields, timestamp)
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="provider.update",
            target_type="model_provider",
            target_id=str(provider_id),
            details={"fields": sorted(fields.keys())},
            ip=ip,
            now=timestamp,
        )
        return self._provider_dict(self.repository.get_provider(provider_id))

    def delete_provider(self, account_id: str, provider_id: int, *, now: datetime | None, ip: str = "") -> None:
        profile = require_profile(self.repository, account_id)
        row = self.repository.get_provider(provider_id)
        if row is None or row["owner_id"] != account_id:
            raise NotFound("Provider not found")
        self.repository.delete_provider(provider_id)
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="provider.delete",
            target_type="model_provider",
            target_id=str(provider_id),
            details={"kind": row["kind"]},
            ip=ip,
            now=now or self.clock.now(),
        )

    def provider_runtime(self, account_id: str, kind: str) -> dict[str, Any] | None:
        """Resolve the model provider for a request: personal config first, then
        platform-provided free embedding/rerank defaults."""
        row = self.repository.default_provider(account_id, kind)
        if row is not None:
            return self._provider_dict(row, include_runtime=True)
        return self._platform_provider_runtime(kind)

    def test_provider(self, account_id: str, provider_id: int) -> dict[str, Any]:
        require_profile(self.repository, account_id)
        row = self.repository.get_provider(provider_id)
        if row is None or row["owner_id"] != account_id:
            raise NotFound("Provider not found")
        runtime = self._provider_dict(row, include_runtime=True)
        return self.gateway.test(runtime)

    # ------------------------------------------------------------------
    # First-run onboarding tour state
    # ------------------------------------------------------------------
    def get_onboarding(self, account_id: str) -> dict[str, Any]:
        require_profile(self.repository, account_id)
        row = self.repository.get_tour_state(account_id)
        version = int(row["tour_completed_version"] or 0) if row else 0
        return {
            "completed": version >= CURRENT_TOUR_VERSION,
            "version": version,
            "current_version": CURRENT_TOUR_VERSION,
        }

    def complete_onboarding(
        self,
        account_id: str,
        *,
        action: str = "completed",
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        timestamp = now or self.clock.now()
        self.repository.set_tour_completed(account_id, CURRENT_TOUR_VERSION, timestamp)
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="onboarding.complete",
            target_type="account_profile",
            target_id=account_id,
            details={"result": action, "version": CURRENT_TOUR_VERSION},
            ip=ip,
            now=timestamp,
        )
        return self.get_onboarding(account_id)

    # ------------------------------------------------------------------
    # User course library (custom courses) and course library overview
    # ------------------------------------------------------------------
    def _custom_course_dict(self, row: Any, *, include_content: bool = False) -> dict[str, Any]:
        course_id = int(row["id"])
        chunk_count = len(self.repository.list_user_course_chunks(course_id))
        data: dict[str, Any] = {
            "id": course_id,
            "name": row["name"],
            "code": row["code"],
            "term": row["term"],
            "description": row["description"],
            "chunk_count": chunk_count,
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }
        if include_content:
            data["content"] = row["content"]
        return data

    def _owned_custom_course(self, account_id: str, course_id: int) -> Any:
        row = self.repository.get_user_course(course_id)
        if row is None or row["account_id"] != account_id:
            raise NotFound("Custom course not found")
        return row

    @staticmethod
    def _clean_custom_course_payload(
        payload: dict[str, Any], existing: Any | None = None
    ) -> dict[str, Any]:
        def pick(key: str, limit: int, *, fallback: str = "") -> str:
            if key in payload and payload[key] is not None:
                value = str(payload[key]).strip()
            elif existing is not None:
                value = str(existing[key] or "")
            else:
                value = fallback
            if len(value) > limit:
                raise ValidationFailed(f"{key} must be at most {limit} characters")
            return value

        name = pick("name", MAX_CUSTOM_COURSE_NAME)
        if not name:
            raise ValidationFailed("Course name must not be empty")
        content = pick("content", MAX_CUSTOM_COURSE_CHARS)
        return {
            "name": name,
            "code": pick("code", MAX_CUSTOM_COURSE_SHORT),
            "term": pick("term", MAX_CUSTOM_COURSE_SHORT),
            "description": pick("description", MAX_CUSTOM_COURSE_DESC),
            "content": content,
        }

    def _rebuild_custom_course_chunks(self, course_id: int, content: str) -> int:
        old_ids = self.repository.delete_user_course_chunks(course_id)
        self.repository.delete_embedding_index("custom", old_ids)
        chunks = chunk_text(content) if str(content or "").strip() else []
        for index, text in enumerate(chunks):
            self.repository.insert_user_course_chunk(course_id, index, text, len(text))
        return len(chunks)

    def list_course_library(self, account_id: str) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        member_ids = (
            set(self.repository.member_course_ids(account_id, profile.role))
            if profile.role != Role.ADMIN
            else set()
        )
        official = []
        official_names: set[str] = set()
        for course in self.repository.list_courses():
            joined = int(course.id) in member_ids
            # Members (and admin) see their courses; non-member students may only *discover*
            # public courses here so they can join them explicitly. Content stays membership-only.
            if not can_discover_course(profile.role, course.visibility, joined):
                continue
            can_join = (
                profile.role == Role.STUDENT
                and not joined
                and course.visibility.value == "public"
            )
            official.append(
                {
                    "id": int(course.id),
                    "code": course.code,
                    "name": course.name,
                    "term": course.term,
                    "visibility": str(course.visibility.value),
                    "joined": joined,
                    "can_join": can_join,
                }
            )
            official_names.add(course.name.strip())
        custom_rows = self.repository.list_user_courses(account_id)
        custom = [self._custom_course_dict(row, include_content=True) for row in custom_rows]
        known_names = official_names | {row["name"].strip() for row in custom_rows}
        suggestions: list[str] = []
        for entry in self.repository.list_timetable(account_id):
            name = str(entry["course_name"] or "").strip()
            if name and name not in known_names and name not in suggestions:
                suggestions.append(name)
        return {"official": official, "custom": custom, "timetable_suggestions": suggestions}

    def create_custom_course(
        self,
        account_id: str,
        payload: dict[str, Any],
        *,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        data = self._clean_custom_course_payload(payload)
        timestamp = now or self.clock.now()
        course_id = self.repository.insert_user_course(
            account_id,
            name=data["name"],
            code=data["code"],
            term=data["term"],
            description=data["description"],
            content=data["content"],
            now=timestamp,
        )
        chunks = self._rebuild_custom_course_chunks(course_id, data["content"])
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="custom_course.create",
            target_type="user_course",
            target_id=str(course_id),
            details={"name": data["name"], "chunks": chunks},
            ip=ip,
            now=timestamp,
        )
        return self._custom_course_dict(
            self.repository.get_user_course(course_id), include_content=True
        )

    def update_custom_course(
        self,
        account_id: str,
        course_id: int,
        payload: dict[str, Any],
        *,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        existing = self._owned_custom_course(account_id, course_id)
        data = self._clean_custom_course_payload(payload, existing)
        timestamp = now or self.clock.now()
        self.repository.update_user_course(
            course_id,
            name=data["name"],
            code=data["code"],
            term=data["term"],
            description=data["description"],
            content=data["content"],
            now=timestamp,
        )
        chunks = self._rebuild_custom_course_chunks(course_id, data["content"])
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="custom_course.update",
            target_type="user_course",
            target_id=str(course_id),
            details={"name": data["name"], "chunks": chunks},
            ip=ip,
            now=timestamp,
        )
        return self._custom_course_dict(
            self.repository.get_user_course(course_id), include_content=True
        )

    def delete_custom_course(
        self, account_id: str, course_id: int, *, now: datetime | None = None, ip: str = ""
    ) -> None:
        profile = require_profile(self.repository, account_id)
        self._owned_custom_course(account_id, course_id)
        old_ids = self.repository.delete_user_course_chunks(course_id)
        self.repository.delete_embedding_index("custom", old_ids)
        self.repository.delete_user_course(course_id)
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="custom_course.delete",
            target_type="user_course",
            target_id=str(course_id),
            details={"chunks": len(old_ids)},
            ip=ip,
            now=now or self.clock.now(),
        )

    # ------------------------------------------------------------------
    # Workspaces
    # ------------------------------------------------------------------
    def _workspace_dict(self, workspace: Any) -> dict[str, Any]:
        workspace_id = int(workspace["id"])
        courses = [
            {
                "id": int(row["id"]),
                "code": row["code"],
                "name": row["name"],
                "term": row["term"],
                "visibility": row["visibility"],
            }
            for row in self.repository.workspace_courses(workspace_id)
        ]
        custom_courses = [
            {
                "id": int(row["id"]),
                "name": row["name"],
                "code": row["code"],
                "term": row["term"],
                "description": row["description"],
            }
            for row in self.repository.workspace_custom_courses(workspace_id)
        ]
        notes = [
            {
                "id": int(note["id"]),
                "title": note["title"],
                "content": note["content"],
                "created_at": note["created_at"],
                "updated_at": note["updated_at"],
            }
            for note in self.repository.list_notes(workspace_id)
        ]
        return {
            "id": workspace_id,
            "name": workspace["name"],
            "include_timetable": bool(workspace["include_timetable"]),
            "courses": courses,
            "course_ids": [course["id"] for course in courses],
            "custom_courses": custom_courses,
            "custom_course_ids": [course["id"] for course in custom_courses],
            "notes": notes,
            "created_at": workspace["created_at"],
            "updated_at": workspace["updated_at"],
        }

    def _validate_workspace_courses(self, account_id: str, course_ids: list[int]) -> list[int]:
        visible = self._visible_courses(account_id)
        cleaned: list[int] = []
        for course_id in course_ids:
            try:
                cid = int(course_id)
            except (TypeError, ValueError) as exc:
                raise ValidationFailed("course_ids must be integers") from exc
            if cid not in visible:
                raise Forbidden("This account cannot access one of the selected courses", rule="BR-11")
            if cid not in cleaned:
                cleaned.append(cid)
        return cleaned

    def _validate_workspace_custom_courses(self, account_id: str, course_ids: list[int]) -> list[int]:
        cleaned: list[int] = []
        for course_id in course_ids:
            try:
                cid = int(course_id)
            except (TypeError, ValueError) as exc:
                raise ValidationFailed("custom_course_ids must be integers") from exc
            row = self.repository.get_user_course(cid)
            if row is None or row["account_id"] != account_id:
                raise Forbidden("This account cannot access one of the selected custom courses")
            if cid not in cleaned:
                cleaned.append(cid)
        return cleaned

    def _ensure_teacher_course_workspaces(
        self, account_id: str, profile: Any, *, now: datetime | None = None, ip: str = ""
    ) -> list[Any]:
        """Teachers get one dedicated Agent per taught course (no cross-course mixing)."""

        timestamp = now or self.clock.now()
        courses = sorted(self.repository.teaching_courses(account_id), key=lambda row: int(row["id"]))
        rows = self.repository.list_workspaces(account_id)
        if not courses:
            if rows:
                return rows
            workspace_id = self.repository.insert_workspace(
                account_id, name="我的教学空间", include_timetable=False, now=timestamp
            )
            self.repository.set_workspace_courses(workspace_id, [])
            self.repository.set_workspace_custom_courses(workspace_id, [])
            self.audit.write(
                actor_id=account_id,
                actor_role=profile.role.value,
                action="workspace.create_default",
                target_type="workspace",
                target_id=str(workspace_id),
                details={"courses": 0, "teacher": True},
                ip=ip,
                now=timestamp,
            )
            return self.repository.list_workspaces(account_id)
        result: list[Any] = []
        for course in courses:
            course_id = int(course["id"])
            matched = None
            for row in rows:
                if self.repository.workspace_course_ids(int(row["id"])) == [course_id]:
                    matched = row
                    break
            if matched is None:
                workspace_id = self.repository.insert_workspace(
                    account_id,
                    name=str(course["name"] or "课程")[:MAX_WORKSPACE_NAME],
                    include_timetable=False,
                    now=timestamp,
                )
                self.repository.set_workspace_courses(workspace_id, [course_id])
                self.repository.set_workspace_custom_courses(workspace_id, [])
                self.audit.write(
                    actor_id=account_id,
                    actor_role=profile.role.value,
                    action="workspace.create_course_agent",
                    target_type="workspace",
                    target_id=str(workspace_id),
                    details={"course_id": course_id},
                    ip=ip,
                    now=timestamp,
                )
                matched = self.repository.get_workspace(workspace_id)
            result.append(matched)
        return result

    def list_workspaces(self, account_id: str, *, now: datetime | None = None, ip: str = "") -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        if profile.role == Role.TEACHER:
            rows = self._ensure_teacher_course_workspaces(account_id, profile, now=now, ip=ip)
            return {"workspaces": [self._workspace_dict(row) for row in rows]}
        rows = self.repository.list_workspaces(account_id)
        if not rows:
            timestamp = now or self.clock.now()
            visible_ids = list(self._visible_courses(account_id).keys())
            workspace_id = self.repository.insert_workspace(
                account_id, name="我的学习空间", include_timetable=True, now=timestamp
            )
            self.repository.set_workspace_courses(workspace_id, visible_ids)
            self.audit.write(
                actor_id=account_id,
                actor_role=profile.role.value,
                action="workspace.create_default",
                target_type="workspace",
                target_id=str(workspace_id),
                details={"courses": len(visible_ids)},
                ip=ip,
                now=timestamp,
            )
            rows = self.repository.list_workspaces(account_id)
        return {"workspaces": [self._workspace_dict(row) for row in rows]}

    def create_workspace(
        self,
        account_id: str,
        *,
        name: str,
        course_ids: list[int],
        custom_course_ids: list[int] | None = None,
        include_timetable: bool = True,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        if profile.role == Role.TEACHER:
            raise Forbidden(
                "教师端 Agent 按所授课程自动创建（一门课一个 Agent），无需手动新建", rule="PR-05"
            )
        cleaned_name = str(name or "").strip()
        if not cleaned_name or len(cleaned_name) > MAX_WORKSPACE_NAME:
            raise ValidationFailed("Workspace name must be 1-60 characters")
        visible_ids = self._validate_workspace_courses(account_id, course_ids)
        custom_ids = self._validate_workspace_custom_courses(account_id, custom_course_ids or [])
        timestamp = now or self.clock.now()
        workspace_id = self.repository.insert_workspace(
            account_id, name=cleaned_name, include_timetable=include_timetable, now=timestamp
        )
        self.repository.set_workspace_courses(workspace_id, visible_ids)
        self.repository.set_workspace_custom_courses(workspace_id, custom_ids)
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="workspace.create",
            target_type="workspace",
            target_id=str(workspace_id),
            details={
                "courses": len(visible_ids),
                "custom_courses": len(custom_ids),
                "include_timetable": include_timetable,
            },
            ip=ip,
            now=timestamp,
        )
        return self._workspace_dict(self.repository.get_workspace(workspace_id))

    def update_workspace(
        self,
        account_id: str,
        workspace_id: int,
        *,
        name: str | None,
        course_ids: list[int] | None,
        custom_course_ids: list[int] | None = None,
        include_timetable: bool | None,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        workspace = self._owned_workspace(account_id, workspace_id)
        new_name = workspace["name"] if name is None else str(name).strip()
        if not new_name or len(new_name) > MAX_WORKSPACE_NAME:
            raise ValidationFailed("Workspace name must be 1-60 characters")
        new_timetable = bool(workspace["include_timetable"]) if include_timetable is None else include_timetable
        timestamp = now or self.clock.now()
        if profile.role == Role.TEACHER:
            if course_ids is not None:
                cleaned = self._validate_workspace_courses(account_id, course_ids)
                if set(cleaned) != set(self.repository.workspace_course_ids(workspace_id)):
                    raise Forbidden("教师 Agent 固定对应所授课程，不能更换或跨课程组合", rule="PR-05")
            if custom_course_ids is not None:
                cleaned_custom = self._validate_workspace_custom_courses(account_id, custom_course_ids)
                if set(cleaned_custom) != set(self.repository.workspace_custom_course_ids(workspace_id)):
                    raise Forbidden("教师课程 Agent 不混合自定义课程", rule="PR-05")
        self.repository.update_workspace(
            workspace_id, name=new_name, include_timetable=new_timetable, now=timestamp
        )
        if course_ids is not None and profile.role != Role.TEACHER:
            cleaned = self._validate_workspace_courses(account_id, course_ids)
            self.repository.set_workspace_courses(workspace_id, cleaned)
        if custom_course_ids is not None and profile.role != Role.TEACHER:
            cleaned_custom = self._validate_workspace_custom_courses(account_id, custom_course_ids)
            self.repository.set_workspace_custom_courses(workspace_id, cleaned_custom)
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="workspace.update",
            target_type="workspace",
            target_id=str(workspace_id),
            details={
                "courses": len(course_ids) if course_ids is not None else None,
                "custom_courses": len(custom_course_ids) if custom_course_ids is not None else None,
            },
            ip=ip,
            now=timestamp,
        )
        return self._workspace_dict(self.repository.get_workspace(workspace_id))

    def delete_workspace(
        self, account_id: str, workspace_id: int, *, now: datetime | None = None, ip: str = ""
    ) -> None:
        profile = require_profile(self.repository, account_id)
        self._owned_workspace(account_id, workspace_id)
        if profile.role == Role.TEACHER:
            raise Forbidden("教师课程 Agent 随所授课程自动维护，不能删除", rule="PR-05")
        self.repository.delete_workspace(workspace_id)
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="workspace.delete",
            target_type="workspace",
            target_id=str(workspace_id),
            details={},
            ip=ip,
            now=now or self.clock.now(),
        )

    # ------------------------------------------------------------------
    # Workspace notes
    # ------------------------------------------------------------------
    def create_note(
        self,
        account_id: str,
        workspace_id: int,
        *,
        title: str,
        content: str,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        self._owned_workspace(account_id, workspace_id)
        cleaned_title = str(title or "").strip()
        cleaned_content = str(content or "").strip()
        if not cleaned_title or len(cleaned_title) > 120:
            raise ValidationFailed("Note title must be 1-120 characters")
        if not cleaned_content or len(cleaned_content) > MAX_NOTE_CHARS:
            raise ValidationFailed(f"Note content must be 1-{MAX_NOTE_CHARS} characters")
        timestamp = now or self.clock.now()
        note_id = self.repository.insert_note(
            workspace_id, account_id, title=cleaned_title, content=cleaned_content, now=timestamp
        )
        chunks = chunk_text(cleaned_content)
        for index, text in enumerate(chunks):
            self.repository.insert_note_chunk(note_id, workspace_id, index, text, len(text))
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="note.create",
            target_type="workspace_note",
            target_id=str(note_id),
            details={"workspace_id": workspace_id, "chunks": len(chunks)},
            ip=ip,
            now=timestamp,
        )
        return self._note_dict(self.repository.get_note(note_id), chunk_count=len(chunks))

    def _note_dict(self, note: Any, *, chunk_count: int | None = None) -> dict[str, Any]:
        if chunk_count is None:
            chunk_count = len(self.repository.list_note_chunks(int(note["id"])))
        return {
            "id": int(note["id"]),
            "workspace_id": int(note["workspace_id"]),
            "title": note["title"],
            "content": note["content"],
            "chunk_count": chunk_count,
            "created_at": note["created_at"],
            "updated_at": note["updated_at"],
        }

    def update_note(
        self,
        account_id: str,
        note_id: int,
        *,
        title: str,
        content: str,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        note = self.repository.get_note(note_id)
        if note is None:
            raise NotFound("Note not found")
        self._owned_workspace(account_id, int(note["workspace_id"]))
        cleaned_title = str(title or "").strip()
        cleaned_content = str(content or "").strip()
        if not cleaned_title or len(cleaned_title) > 120:
            raise ValidationFailed("Note title must be 1-120 characters")
        if not cleaned_content or len(cleaned_content) > MAX_NOTE_CHARS:
            raise ValidationFailed(f"Note content must be 1-{MAX_NOTE_CHARS} characters")
        timestamp = now or self.clock.now()
        self.repository.update_note(note_id, title=cleaned_title, content=cleaned_content, now=timestamp)
        self.repository.delete_note_chunks(note_id)
        chunks = chunk_text(cleaned_content)
        for index, text in enumerate(chunks):
            self.repository.insert_note_chunk(note_id, int(note["workspace_id"]), index, text, len(text))
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="note.update",
            target_type="workspace_note",
            target_id=str(note_id),
            details={"chunks": len(chunks)},
            ip=ip,
            now=timestamp,
        )
        return self._note_dict(self.repository.get_note(note_id), chunk_count=len(chunks))

    def delete_note(self, account_id: str, note_id: int, *, now: datetime | None = None, ip: str = "") -> None:
        profile = require_profile(self.repository, account_id)
        note = self.repository.get_note(note_id)
        if note is None:
            raise NotFound("Note not found")
        self._owned_workspace(account_id, int(note["workspace_id"]))
        self.repository.delete_note(note_id)
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="note.delete",
            target_type="workspace_note",
            target_id=str(note_id),
            details={},
            ip=ip,
            now=now or self.clock.now(),
        )

    # ------------------------------------------------------------------
    # Timetable
    # ------------------------------------------------------------------
    @staticmethod
    def _timetable_dict(row: Any) -> dict[str, Any]:
        return {
            "id": int(row["id"]),
            "course_name": row["course_name"],
            "weekday": int(row["weekday"]),
            "start_period": row["start_period"],
            "end_period": row["end_period"],
            "start_time": row["start_time"],
            "end_time": row["end_time"],
            "location": row["location"],
            "teacher": row["teacher"],
            "weeks": row["weeks"],
            "note": row["note"],
        }

    @staticmethod
    def _validate_timetable_payload(payload: dict[str, Any]) -> dict[str, Any]:
        name = str(payload.get("course_name", "")).strip()
        if not name or len(name) > MAX_TIMETABLE_NAME:
            raise ValidationFailed("course_name must be 1-80 characters")
        try:
            weekday = int(payload.get("weekday"))
        except (TypeError, ValueError) as exc:
            raise ValidationFailed("weekday must be 1-7") from exc
        if not 1 <= weekday <= 7:
            raise ValidationFailed("weekday must be 1-7")
        start_period = payload.get("start_period")
        end_period = payload.get("end_period")
        for label, value in (("start_period", start_period), ("end_period", end_period)):
            if value is not None:
                try:
                    value = int(value)
                except (TypeError, ValueError) as exc:
                    raise ValidationFailed(f"{label} must be an integer") from exc
                if not 1 <= value <= 16:
                    raise ValidationFailed(f"{label} must be 1-16")
                if label == "start_period":
                    start_period = value
                else:
                    end_period = value
        if start_period is not None and end_period is not None and start_period > end_period:
            raise ValidationFailed("start_period must not exceed end_period")
        return {
            "course_name": name,
            "weekday": weekday,
            "start_period": start_period,
            "end_period": end_period,
            "start_time": str(payload.get("start_time") or "").strip()[:10],
            "end_time": str(payload.get("end_time") or "").strip()[:10],
            "location": str(payload.get("location") or "").strip()[:80],
            "teacher": str(payload.get("teacher") or "").strip()[:60],
            "weeks": str(payload.get("weeks") or "").strip()[:60],
            "note": str(payload.get("note") or "").strip()[:200],
        }

    # ------------------------------------------------------------------
    # Academic term (校历) and bell schedule (作息时间)
    # ------------------------------------------------------------------
    @staticmethod
    def _term_dict(row: Any) -> dict[str, Any]:
        return {
            "id": int(row["id"]),
            "name": row["name"],
            "start_date": row["start_date"],
            "total_weeks": int(row["total_weeks"]),
            "week_offset": int(row["week_offset"]),
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    @staticmethod
    def _bell_dict(row: Any) -> dict[str, Any]:
        try:
            periods = json.loads(row["periods_json"] or "[]")
        except (TypeError, ValueError):
            periods = []
        return {
            "id": int(row["id"]),
            "name": row["name"],
            "day_start": row["day_start"],
            "class_minutes": int(row["class_minutes"]),
            "break_minutes": int(row["break_minutes"]),
            "lunch_after_period": int(row["lunch_after_period"]),
            "lunch_minutes": int(row["lunch_minutes"]),
            "periods_per_day": int(row["periods_per_day"]),
            "periods": periods if isinstance(periods, list) else [],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def get_timetable_settings(self, account_id: str, *, now: datetime | None = None) -> dict[str, Any]:
        require_profile(self.repository, account_id)
        timestamp = now or self.clock.now()
        term_row = self.repository.get_academic_term(account_id)
        bell_row = self.repository.get_bell_schedule(account_id)
        term = self._term_dict(term_row) if term_row else None
        bell = self._bell_dict(bell_row) if bell_row else None
        week_info = term_week_info(term, timestamp.date())
        monday = timestamp.date() - timedelta(days=timestamp.isoweekday() - 1)
        defaults = {
            "term": {
                "name": "本学期",
                "start_date": "",
                "total_weeks": 20,
                "week_offset": 0,
                "suggested_monday": monday.isoformat(),
            },
            "bell": default_bell_settings(),
        }
        return {
            "term": term,
            "bell": bell,
            "today": timestamp.date().isoformat(),
            "weekday": timestamp.isoweekday(),
            "current_week": week_info.get("week"),
            "week_phase": week_info["phase"],
            "defaults": defaults,
        }

    def save_timetable_settings(
        self,
        account_id: str,
        payload: dict[str, Any],
        *,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        if not isinstance(payload, dict) or ("term" not in payload and "bell" not in payload):
            raise ValidationFailed("请提供要保存的校历或作息配置")
        timestamp = now or self.clock.now()

        if payload.get("term") is not None:
            raw_term = payload["term"]
            if not isinstance(raw_term, dict):
                raise ValidationFailed("校历配置格式不正确")
            name = str(raw_term.get("name") or "本学期").strip()
            if not name or len(name) > MAX_TERM_NAME:
                raise ValidationFailed(f"学期名称需为 1-{MAX_TERM_NAME} 个字符")
            start_raw = str(raw_term.get("start_date") or "").strip()
            try:
                start = date.fromisoformat(start_raw)
            except ValueError as exc:
                raise ValidationFailed("第一周开始日期格式应为 YYYY-MM-DD，例如 2026-09-07") from exc
            if not 2020 <= start.year <= 2100:
                raise ValidationFailed("第一周开始日期超出合理范围")
            try:
                total_weeks = int(raw_term.get("total_weeks", 20))
                week_offset = int(raw_term.get("week_offset", 0))
            except (TypeError, ValueError) as exc:
                raise ValidationFailed("总周数或周次校准必须为整数") from exc
            if not 1 <= total_weeks <= 30:
                raise ValidationFailed("学期总周数需在 1-30 之间")
            if not -10 <= week_offset <= 10:
                raise ValidationFailed("周次校准偏移需在 -10 到 10 之间")
            self.repository.upsert_academic_term(
                account_id,
                name=name,
                start_date=start.isoformat(),
                total_weeks=total_weeks,
                week_offset=week_offset,
                now=timestamp,
            )

        if payload.get("bell") is not None:
            raw_bell = payload["bell"]
            if not isinstance(raw_bell, dict):
                raise ValidationFailed("作息时间配置格式不正确")
            name = str(raw_bell.get("name") or "默认作息").strip()
            if not name or len(name) > MAX_BELL_NAME:
                raise ValidationFailed(f"作息名称需为 1-{MAX_BELL_NAME} 个字符")
            try:
                day_start_minutes = parse_hhmm(raw_bell.get("day_start", "08:00"))
                day_start = f"{day_start_minutes // 60:02d}:{day_start_minutes % 60:02d}"
                class_minutes = int(raw_bell.get("class_minutes", 45))
                break_minutes = int(raw_bell.get("break_minutes", 10))
                lunch_after_period = int(raw_bell.get("lunch_after_period", 4))
                lunch_minutes = int(raw_bell.get("lunch_minutes", 90))
                periods_per_day = int(raw_bell.get("periods_per_day", 12))
            except (TypeError, ValueError) as exc:
                raise ValidationFailed(str(exc) or "作息配置格式不正确") from exc
            try:
                periods = generate_bell_periods(
                    day_start=day_start,
                    class_minutes=class_minutes,
                    break_minutes=break_minutes,
                    lunch_after_period=lunch_after_period,
                    lunch_minutes=lunch_minutes,
                    periods_per_day=periods_per_day,
                )
            except ValueError as exc:
                raise ValidationFailed(str(exc)) from exc
            self.repository.upsert_bell_schedule(
                account_id,
                name=name,
                day_start=day_start,
                class_minutes=class_minutes,
                break_minutes=break_minutes,
                lunch_after_period=lunch_after_period,
                lunch_minutes=lunch_minutes,
                periods_per_day=periods_per_day,
                periods_json=json.dumps(periods, ensure_ascii=False),
                now=timestamp,
            )

        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="timetable.settings.update",
            target_type="timetable_settings",
            target_id=account_id,
            details={
                "term": payload.get("term") is not None,
                "bell": payload.get("bell") is not None,
            },
            ip=ip,
            now=timestamp,
        )
        return self.get_timetable_settings(account_id, now=timestamp)

    def list_timetable(self, account_id: str) -> dict[str, Any]:
        require_profile(self.repository, account_id)
        entries = [self._timetable_dict(row) for row in self.repository.list_timetable(account_id)]
        return {"entries": entries}

    def create_timetable(
        self, account_id: str, payload: dict[str, Any], *, now: datetime | None = None, ip: str = ""
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        data = self._validate_timetable_payload(payload)
        timestamp = now or self.clock.now()
        entry_id = self.repository.insert_timetable_entry(account_id, data, timestamp)
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="timetable.create",
            target_type="timetable_entry",
            target_id=str(entry_id),
            details={"weekday": data["weekday"]},
            ip=ip,
            now=timestamp,
        )
        return self._timetable_dict(self.repository.get_timetable_entry(entry_id))

    def update_timetable(
        self,
        account_id: str,
        entry_id: int,
        payload: dict[str, Any],
        *,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        require_profile(self.repository, account_id)
        row = self.repository.get_timetable_entry(entry_id)
        if row is None or row["account_id"] != account_id:
            raise NotFound("Timetable entry not found")
        data = self._validate_timetable_payload(payload)
        self.repository.update_timetable_entry(entry_id, data, now or self.clock.now())
        return self._timetable_dict(self.repository.get_timetable_entry(entry_id))

    def delete_timetable(
        self, account_id: str, entry_id: int, *, now: datetime | None = None, ip: str = ""
    ) -> None:
        profile = require_profile(self.repository, account_id)
        row = self.repository.get_timetable_entry(entry_id)
        if row is None or row["account_id"] != account_id:
            raise NotFound("Timetable entry not found")
        self.repository.delete_timetable_entry(entry_id)
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="timetable.delete",
            target_type="timetable_entry",
            target_id=str(entry_id),
            details={},
            ip=ip,
            now=now or self.clock.now(),
        )

    def import_timetable(
        self,
        account_id: str,
        entries: list[dict[str, Any]],
        *,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        if not entries:
            raise ValidationFailed("没有可导入的课程安排")
        if len(entries) > 200:
            raise ValidationFailed("单次最多导入 200 条课程安排")
        timestamp = now or self.clock.now()
        cleaned: list[dict[str, Any]] = []
        seen: set[tuple[Any, ...]] = set()
        for raw in entries:
            data = self._validate_timetable_payload(raw)
            key = (
                data["course_name"],
                data["weekday"],
                data["start_period"],
                data["end_period"],
                data["start_time"],
                data["location"],
            )
            if key in seen:
                continue
            seen.add(key)
            cleaned.append(data)
        created: list[dict[str, Any]] = []
        for data in cleaned:
            entry_id = self.repository.insert_timetable_entry(account_id, data, timestamp)
            created.append(self._timetable_dict(self.repository.get_timetable_entry(entry_id)))
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="timetable.import",
            target_type="timetable",
            target_id=account_id,
            details={"entries": len(created)},
            ip=ip,
            now=timestamp,
        )
        return {"entries": created, "count": len(created)}

    # ------------------------------------------------------------------
    # Conversations and messages
    # ------------------------------------------------------------------
    def _conversation_dict(self, row: Any) -> dict[str, Any]:
        return {
            "id": int(row["id"]),
            "workspace_id": int(row["workspace_id"]),
            "title": row["title"],
            "created_at": row["created_at"],
            "updated_at": row["updated_at"],
        }

    def list_conversations(self, account_id: str, workspace_id: int | None = None) -> dict[str, Any]:
        require_profile(self.repository, account_id)
        rows = self.repository.list_conversations(account_id, workspace_id)
        return {"conversations": [self._conversation_dict(row) for row in rows]}

    def create_conversation(
        self,
        account_id: str,
        workspace_id: int,
        *,
        title: str = "新对话",
        now: datetime | None = None,
    ) -> dict[str, Any]:
        require_profile(self.repository, account_id)
        self._owned_workspace(account_id, workspace_id)
        cleaned = str(title or "").strip()[:60] or "新对话"
        timestamp = now or self.clock.now()
        conversation_id = self.repository.insert_conversation(workspace_id, account_id, cleaned, timestamp)
        return self._conversation_dict(self.repository.get_conversation(conversation_id))

    def update_conversation(
        self,
        account_id: str,
        conversation_id: int,
        *,
        title: str | None,
        workspace_id: int | None,
        now: datetime | None = None,
    ) -> dict[str, Any]:
        self._owned_conversation(account_id, conversation_id)
        if workspace_id is not None:
            self._owned_workspace(account_id, workspace_id)
        cleaned_title = None
        if title is not None:
            cleaned_title = str(title).strip()[:60] or "新对话"
        self.repository.update_conversation(
            conversation_id, title=cleaned_title, workspace_id=workspace_id, now=now or self.clock.now()
        )
        return self._conversation_dict(self.repository.get_conversation(conversation_id))

    def delete_conversation(self, account_id: str, conversation_id: int) -> None:
        self._owned_conversation(account_id, conversation_id)
        attachment_chunk_ids = [
            int(row["attachment_chunk_id"])
            for row in self.repository.list_conversation_attachment_chunks(conversation_id)
        ]
        self.repository.delete_conversation(conversation_id)
        if attachment_chunk_ids:
            self.repository.delete_embedding_index("attachment", attachment_chunk_ids)

    # ------------------------------------------------------------------
    # Conversation attachments (files uploaded from the chat composer)
    # ------------------------------------------------------------------
    @staticmethod
    def _attachment_dict(row: Any) -> dict[str, Any]:
        return {
            "id": int(row["id"]),
            "conversation_id": int(row["conversation_id"]),
            "filename": row["filename"],
            "kind": row["kind"],
            "mime": row["mime"],
            "size": int(row["size"]),
            "status": row["status"],
            "text_chars": int(row["text_chars"]),
            "chunk_count": int(row["chunk_count"]),
            "error": row["error"] or "",
            "detail": _parse_extra(row["detail_json"]),
            "created_at": row["created_at"],
        }

    def list_attachments(self, account_id: str, conversation_id: int) -> dict[str, Any]:
        self._owned_conversation(account_id, conversation_id)
        rows = self.repository.list_conversation_attachments(conversation_id)
        return {"attachments": [self._attachment_dict(row) for row in rows]}

    def ensure_attachment_quota(
        self, account_id: str, conversation_id: int, size: int, *, max_bytes: int
    ) -> None:
        """Cheap pre-checks before the (possibly slow) parsing step."""

        self._owned_conversation(account_id, conversation_id)
        if size <= 0:
            raise ValidationFailed("文件内容为空", rule="ATTACH-01")
        if size > max_bytes:
            raise ValidationFailed("文件超过 50MB 上限", rule="ATTACH-01")
        count = self.repository.count_conversation_attachments(conversation_id)
        if count >= MAX_ATTACHMENTS_PER_CONVERSATION:
            raise ValidationFailed(
                f"每个对话最多保留 {MAX_ATTACHMENTS_PER_CONVERSATION} 个附件，请先删除不需要的附件",
                rule="ATTACH-02",
            )

    def save_attachment(
        self,
        account_id: str,
        conversation_id: int,
        *,
        filename: str,
        content_type: str,
        size: int,
        parsed: Any,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        conversation = self._owned_conversation(account_id, conversation_id)
        timestamp = now or self.clock.now()
        clean_name = (filename or "附件").replace("\\", "/").split("/")[-1].strip()[:120] or "附件"
        chunks = chunk_text(parsed.text)[:MAX_ATTACHMENT_CHUNKS]
        if not chunks:
            raise ValidationFailed("文件中没有可提取的文字内容", rule="ATTACH-01")
        attachment_id = self.repository.insert_attachment(
            account_id,
            conversation_id,
            filename=clean_name,
            kind=getattr(parsed, "kind", "text") or "text",
            mime=content_type or "",
            size=size,
            status="ready",
            text_chars=len(parsed.text),
            chunk_count=len(chunks),
            error="",
            detail_json=json.dumps(getattr(parsed, "meta", {}) or {}, ensure_ascii=False),
            now=timestamp,
        )
        for index, text in enumerate(chunks):
            self.repository.insert_attachment_chunk(
                attachment_id, account_id, conversation_id, index, text, timestamp
            )
        embedding_provider = self.provider_runtime(account_id, "embedding")
        if embedding_provider is not None and self.gateway is not None and self.vector_store is not None:
            try:
                candidates = [
                    {
                        "source_type": "attachment",
                        "attachment_chunk_id": int(row["attachment_chunk_id"]),
                        "chunk_id": None,
                        "note_chunk_id": None,
                        "custom_chunk_id": None,
                        "conversation_id": conversation_id,
                        "document_id": None,
                        "course_id": None,
                        "course_name": "",
                        "document_title": clean_name,
                        "text": row["text"],
                    }
                    for row in self.repository.list_conversation_attachment_chunks(conversation_id)
                ]
                self._embed_and_index(
                    account_id=account_id,
                    workspace_id=int(conversation["workspace_id"]),
                    candidates=candidates,
                    provider=embedding_provider,
                    now=timestamp,
                )
            except Exception:
                # Embedding is lazy-indexed again on the next retrieval; upload still succeeds.
                pass
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="chat.attachment.upload",
            target_type="conversation",
            target_id=str(conversation_id),
            details={"attachment_id": attachment_id, "filename": clean_name, "kind": parsed.kind, "chunks": len(chunks)},
            ip=ip,
            now=timestamp,
        )
        return self._attachment_dict(self.repository.get_attachment(attachment_id))

    def delete_attachment(
        self,
        account_id: str,
        conversation_id: int,
        attachment_id: int,
        *,
        now: datetime | None = None,
        ip: str = "",
    ) -> None:
        profile = require_profile(self.repository, account_id)
        self._owned_conversation(account_id, conversation_id)
        row = self.repository.get_attachment(attachment_id)
        if row is None or int(row["conversation_id"]) != int(conversation_id):
            raise NotFound("Attachment not found")
        chunk_ids = self.repository.list_attachment_chunk_ids(attachment_id)
        self.repository.delete_attachment(attachment_id)
        if chunk_ids:
            self.repository.delete_embedding_index("attachment", chunk_ids)
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="chat.attachment.delete",
            target_type="conversation",
            target_id=str(conversation_id),
            details={"attachment_id": int(attachment_id), "filename": row["filename"]},
            ip=ip,
            now=now or self.clock.now(),
        )

    def resolve_attachment_meta(self, conversation_id: int, attachment_ids: list[int] | None) -> list[dict[str, Any]]:
        wanted = {int(item) for item in (attachment_ids or [])}
        if not wanted:
            return []
        rows = self.repository.list_conversation_attachments(conversation_id)
        result = []
        for row in rows:
            if int(row["id"]) not in wanted:
                continue
            result.append({"id": int(row["id"]), "filename": row["filename"], "kind": row["kind"]})
        return result

    def list_messages(self, account_id: str, conversation_id: int) -> dict[str, Any]:
        conversation = self._owned_conversation(account_id, conversation_id)
        rows = self.repository.list_messages(conversation_id, 200)
        messages = []
        for row in rows:
            citations = [
                {
                    "id": int(item["id"]),
                    "source_type": item["source_type"],
                    "chunk_id": item["chunk_id"],
                    "note_chunk_id": item["note_chunk_id"],
                    "custom_chunk_id": item["custom_chunk_id"],
                    "attachment_chunk_id": item["attachment_chunk_id"],
                    "document_id": item["document_id"],
                    "course_id": item["course_id"],
                    "course_name": item["course_name"],
                    "document_title": item["document_title"],
                    "snippet": item["snippet"],
                    "score": float(item["score"]),
                    "rank": int(item["rank"]),
                }
                for item in self.repository.list_message_citations(int(row["id"]))
            ]
            messages.append(
                {
                    "id": int(row["id"]),
                    "role": row["role"],
                    "content": row["content"],
                    "mode": row["mode"],
                    "meta": _parse_extra(row["meta_json"]),
                    "citations": citations,
                    "created_at": row["created_at"],
                }
            )
        return {
            "conversation": self._conversation_dict(conversation),
            "messages": messages,
            "attachments": [
                self._attachment_dict(row)
                for row in self.repository.list_conversation_attachments(conversation_id)
            ],
        }

    # ------------------------------------------------------------------
    # RAG retrieval
    # ------------------------------------------------------------------
    @staticmethod
    def _candidate_source_id(candidate: dict[str, Any]) -> int:
        source_type = candidate.get("source_type")
        if source_type == "document":
            return int(candidate.get("chunk_id") or 0)
        if source_type == "note":
            return int(candidate.get("note_chunk_id") or 0)
        if source_type == "attachment":
            return int(candidate.get("attachment_chunk_id") or 0)
        return int(candidate.get("custom_chunk_id") or 0)

    def _embed_and_index(
        self,
        *,
        account_id: str,
        workspace_id: int,
        candidates: list[dict[str, Any]],
        provider: dict[str, Any],
        now: datetime,
        force: bool = False,
    ) -> tuple[str, int] | None:
        from ...integrations.vector_store import collection_name

        signature = f"p{provider['id']}:{provider['model']}"
        doc_ids = [c["chunk_id"] for c in candidates if c["source_type"] == "document"]
        note_ids = [c["note_chunk_id"] for c in candidates if c["source_type"] == "note"]
        custom_ids = [c["custom_chunk_id"] for c in candidates if c["source_type"] == "custom"]
        attachment_ids = [c["attachment_chunk_id"] for c in candidates if c["source_type"] == "attachment"]
        doc_states = self.repository.embedding_states("document", doc_ids)
        note_states = self.repository.embedding_states("note", note_ids)
        custom_states = self.repository.embedding_states("custom", custom_ids)
        attachment_states = self.repository.embedding_states("attachment", attachment_ids)

        def _state(candidate: dict[str, Any]) -> tuple[str, int] | None:
            source_type = candidate["source_type"]
            if source_type == "document":
                return doc_states.get(candidate["chunk_id"])
            if source_type == "note":
                return note_states.get(candidate["note_chunk_id"])
            if source_type == "attachment":
                return attachment_states.get(candidate["attachment_chunk_id"])
            return custom_states.get(candidate["custom_chunk_id"])

        missing = [
            c for c in candidates if not _state(c) or _state(c)[0] != signature  # type: ignore[index]
        ]
        existing_dims = {
            int(state[1])
            for state in list(doc_states.values())
            + list(note_states.values())
            + list(custom_states.values())
            + list(attachment_states.values())
            if state[0] == signature and int(state[1]) > 0
        }
        if force:
            missing = list(candidates)
        if not missing:
            if len(existing_dims) == 1:
                dim = next(iter(existing_dims))
                return (collection_name(signature, dim), dim)
            # Dimension metadata is missing or inconsistent; rebuild all vectors for this batch.
            missing = list(candidates) if existing_dims else []
            if not missing:
                return None
        collection = ""
        dim = 0
        batch_size = 24
        for start in range(0, len(missing), batch_size):
            batch = missing[start : start + batch_size]
            vectors = self.gateway.embed([item["text"][:4000] for item in batch], provider)
            if not vectors:
                raise ValidationFailed("Embedding provider returned no vectors")
            batch_dim = len(vectors[0])
            if dim and batch_dim != dim:
                raise ValidationFailed("Embedding provider returned inconsistent vector dimensions")
            dim = batch_dim
            collection = collection_name(signature, dim)
            points = []
            for item, vector in zip(batch, vectors):
                source_type = item["source_type"]
                source_id = self._candidate_source_id(item)
                points.append(
                    {
                        "id": self.vector_store.point_id(source_type, int(source_id)),
                        "vector": vector,
                        "payload": {
                            "source_type": source_type,
                            "source_id": int(source_id),
                            "course_id": item.get("course_id"),
                            "user_course_id": item.get("user_course_id"),
                            "workspace_id": workspace_id,
                            "document_id": item.get("document_id"),
                            "conversation_id": item.get("conversation_id"),
                        },
                    }
                )
            self.vector_store.upsert(collection, dim, points)
            for item in batch:
                source_type = item["source_type"]
                source_id = self._candidate_source_id(item)
                self.repository.upsert_embedding_index(source_type, int(source_id), signature, dim, now)
        return (collection, dim) if collection else None

    def retrieve(
        self,
        account_id: str,
        workspace_id: int,
        query: str,
        *,
        now: datetime,
        top_k: int | None = None,
        conversation_id: int | None = None,
    ) -> dict[str, Any]:
        embedding_provider = self.provider_runtime(account_id, "embedding")
        if embedding_provider is None:
            return {"hits": [], "missing": "embedding", "rerank_used": False}
        # Defense in depth: even if a workspace still references a course the account is not
        # (or no longer) a member of, only member-visible courses are eligible for retrieval.
        allowed_courses = self._visible_courses(account_id)
        courses = [
            course_id
            for course_id in self.repository.workspace_course_ids(workspace_id)
            if int(course_id) in allowed_courses
        ]
        custom_course_ids = self.repository.workspace_custom_course_ids(workspace_id)
        candidates: list[dict[str, Any]] = []
        for row in self.repository.list_published_chunks_for_courses(courses):
            candidates.append(
                {
                    "source_type": "document",
                    "chunk_id": int(row["chunk_id"]),
                    "note_chunk_id": None,
                    "custom_chunk_id": None,
                    "document_id": int(row["document_id"]),
                    "course_id": int(row["course_id"]),
                    "course_name": row["course_name"],
                    "document_title": row["title"],
                    "text": row["text"],
                }
            )
        for row in self.repository.list_workspace_note_chunks(workspace_id):
            candidates.append(
                {
                    "source_type": "note",
                    "chunk_id": None,
                    "note_chunk_id": int(row["note_chunk_id"]),
                    "custom_chunk_id": None,
                    "document_id": None,
                    "course_id": None,
                    "course_name": "",
                    "document_title": row["title"],
                    "text": row["text"],
                }
            )
        for row in self.repository.list_workspace_custom_chunks(workspace_id):
            candidates.append(
                {
                    "source_type": "custom",
                    "chunk_id": None,
                    "note_chunk_id": None,
                    "custom_chunk_id": int(row["custom_chunk_id"]),
                    "document_id": None,
                    "course_id": None,
                    "user_course_id": int(row["user_course_id"]),
                    "course_name": row["course_name"],
                    "document_title": f"{row['title']} · 我的课程资料",
                    "text": row["text"],
                }
            )
        has_attachments = False
        if conversation_id is not None:
            for row in self.repository.list_conversation_attachment_chunks(conversation_id):
                has_attachments = True
                candidates.append(
                    {
                        "source_type": "attachment",
                        "chunk_id": None,
                        "note_chunk_id": None,
                        "custom_chunk_id": None,
                        "attachment_chunk_id": int(row["attachment_chunk_id"]),
                        "conversation_id": int(conversation_id),
                        "document_id": None,
                        "course_id": None,
                        "course_name": "",
                        "document_title": row["filename"],
                        "text": row["text"],
                    }
                )
        if not candidates:
            return {"hits": [], "missing": None, "rerank_used": False}
        indexed = self._embed_and_index(
            account_id=account_id,
            workspace_id=workspace_id,
            candidates=candidates,
            provider=embedding_provider,
            now=now,
        )
        if indexed is None:
            return {"hits": [], "missing": None, "rerank_used": False}
        collection, dim = indexed
        query_vector = self.gateway.embed([query], embedding_provider)[0]
        if len(query_vector) != dim:
            # Stale index metadata (e.g. provider dimension changed): rebuild every candidate vector once.
            indexed = self._embed_and_index(
                account_id=account_id,
                workspace_id=workspace_id,
                candidates=candidates,
                provider=embedding_provider,
                now=now,
                force=True,
            )
            if indexed is None:
                return {"hits": [], "missing": None, "rerank_used": False}
            collection, dim = indexed
            if len(query_vector) != dim:
                raise ValidationFailed("Embedding dimension changed; please re-index by changing provider")
        from qdrant_client import models as qmodels

        should: list[Any] = []
        if courses:
            should.append(
                qmodels.Filter(
                    must=[
                        qmodels.FieldCondition(key="source_type", match=qmodels.MatchValue(value="document")),
                        qmodels.FieldCondition(key="course_id", match=qmodels.MatchAny(any=courses)),
                    ]
                )
            )
        has_notes = any(c["source_type"] == "note" for c in candidates)
        if has_notes:
            should.append(
                qmodels.Filter(
                    must=[
                        qmodels.FieldCondition(key="source_type", match=qmodels.MatchValue(value="note")),
                        qmodels.FieldCondition(
                            key="workspace_id", match=qmodels.MatchValue(value=workspace_id)
                        ),
                    ]
                )
            )
        if custom_course_ids:
            should.append(
                qmodels.Filter(
                    must=[
                        qmodels.FieldCondition(key="source_type", match=qmodels.MatchValue(value="custom")),
                        qmodels.FieldCondition(
                            key="user_course_id", match=qmodels.MatchAny(any=custom_course_ids)
                        ),
                    ]
                )
            )
        if has_attachments and conversation_id is not None:
            should.append(
                qmodels.Filter(
                    must=[
                        qmodels.FieldCondition(key="source_type", match=qmodels.MatchValue(value="attachment")),
                        qmodels.FieldCondition(
                            key="conversation_id", match=qmodels.MatchValue(value=int(conversation_id))
                        ),
                    ]
                )
            )
        search_filter = qmodels.Filter(should=should) if should else None
        limit = max(self.settings.retrieval_candidates if self.settings else 20, 10)
        results = self.vector_store.search(collection, query_vector, limit=limit, filter_=search_filter)
        index_by_key = {}
        for idx, candidate in enumerate(candidates):
            key = (candidate["source_type"], self._candidate_source_id(candidate))
            index_by_key[key] = idx
        dense_scores: dict[int, float] = {}
        for result in results:
            payload = result["payload"]
            key = (payload.get("source_type"), int(payload.get("source_id", 0)))
            idx = index_by_key.get(key)
            if idx is not None:
                dense_scores[idx] = max(0.0, float(result["score"]))

        hits = hybrid_retrieve(
            query,
            candidates,
            dense_scores=dense_scores,
            top_k=top_k or (self.settings.retrieval_top_k if self.settings else 5),
            threshold=0.16,
        )
        rerank_used = False
        rerank_provider = self.provider_runtime(account_id, "rerank")
        if hits and rerank_provider is not None and (self.settings.rerank_enabled if self.settings else True):
            try:
                scores = self.gateway.rerank(query, [hit["text"][:1500] for hit in hits], rerank_provider)
                hits = apply_rerank(
                    hits, scores, top_k=top_k or (self.settings.retrieval_top_k if self.settings else 5)
                )
                rerank_used = True
            except Exception:
                rerank_used = False
        enriched = []
        for hit in hits:
            enriched.append({**hit, "snippet": snippet(hit.get("text", ""), 220)})
        return {"hits": enriched, "missing": None, "rerank_used": rerank_used}


    def course_retrieve(
        self,
        account_id: str,
        course_id: int,
        query: str,
        *,
        now: datetime,
        top_k: int | None = None,
        workspace_id: int = 0,
    ) -> dict[str, Any]:
        """Retrieve published chunks of a single course (used by assignment/lecture tools)."""

        embedding_provider = self.provider_runtime(account_id, "embedding")
        if embedding_provider is None:
            return {"hits": [], "missing": "embedding", "rerank_used": False}
        if int(course_id) not in self._visible_courses(account_id):
            return {"hits": [], "missing": None, "rerank_used": False}
        candidates: list[dict[str, Any]] = []
        for row in self.repository.list_published_chunks_for_courses([int(course_id)]):
            candidates.append(
                {
                    "source_type": "document",
                    "chunk_id": int(row["chunk_id"]),
                    "note_chunk_id": None,
                    "custom_chunk_id": None,
                    "attachment_chunk_id": None,
                    "document_id": int(row["document_id"]),
                    "course_id": int(row["course_id"]),
                    "course_name": row["course_name"],
                    "document_title": row["title"],
                    "text": row["text"],
                }
            )
        if not candidates:
            return {"hits": [], "missing": None, "rerank_used": False}
        indexed = self._embed_and_index(
            account_id=account_id,
            workspace_id=workspace_id,
            candidates=candidates,
            provider=embedding_provider,
            now=now,
        )
        if indexed is None:
            return {"hits": [], "missing": None, "rerank_used": False}
        collection, dim = indexed
        query_vector = self.gateway.embed([query], embedding_provider)[0]
        if len(query_vector) != dim:
            # Stale index metadata (e.g. provider dimension changed): rebuild every candidate vector once.
            indexed = self._embed_and_index(
                account_id=account_id,
                workspace_id=workspace_id,
                candidates=candidates,
                provider=embedding_provider,
                now=now,
                force=True,
            )
            if indexed is None:
                return {"hits": [], "missing": None, "rerank_used": False}
            collection, dim = indexed
            if len(query_vector) != dim:
                raise ValidationFailed("Embedding dimension changed; please re-index by changing provider")
        from qdrant_client import models as qmodels

        search_filter = qmodels.Filter(
            should=[
                qmodels.Filter(
                    must=[
                        qmodels.FieldCondition(key="source_type", match=qmodels.MatchValue(value="document")),
                        qmodels.FieldCondition(
                            key="course_id", match=qmodels.MatchValue(value=int(course_id))
                        ),
                    ]
                )
            ]
        )
        limit = max(self.settings.retrieval_candidates if self.settings else 20, 10)
        results = self.vector_store.search(collection, query_vector, limit=limit, filter_=search_filter)
        index_by_key = {
            (candidate["source_type"], self._candidate_source_id(candidate)): index
            for index, candidate in enumerate(candidates)
        }
        dense_scores: dict[int, float] = {}
        for result in results:
            payload = result["payload"]
            key = (payload.get("source_type"), int(payload.get("source_id", 0)))
            idx = index_by_key.get(key)
            if idx is not None:
                dense_scores[idx] = max(0.0, float(result["score"]))
        hits = hybrid_retrieve(
            query,
            candidates,
            dense_scores=dense_scores,
            top_k=top_k or 4,
            threshold=0.16,
        )
        rerank_used = False
        rerank_provider = self.provider_runtime(account_id, "rerank")
        if hits and rerank_provider is not None and (self.settings.rerank_enabled if self.settings else True):
            try:
                scores = self.gateway.rerank(query, [hit["text"][:1500] for hit in hits], rerank_provider)
                hits = apply_rerank(hits, scores, top_k=top_k or 4)
                rerank_used = True
            except Exception:
                rerank_used = False
        return {
            "hits": [{**hit, "snippet": snippet(hit.get("text", ""), 220)} for hit in hits],
            "missing": None,
            "rerank_used": rerank_used,
        }

    def _teacher_course_for_workspace(self, account_id: str, profile: Any, workspace_id: int) -> Any | None:
        """Return the single course row when a teacher's workspace is its course Agent."""

        if profile.role != Role.TEACHER:
            return None
        course_ids = self.repository.workspace_course_ids(int(workspace_id))
        if len(course_ids) != 1:
            return None
        course_id = int(course_ids[0])
        if not self.repository.is_member(course_id, account_id, "teacher"):
            return None
        return self.repository.get_course(course_id)

    # ------------------------------------------------------------------
    # Agent conversation orchestration support
    # ------------------------------------------------------------------
    @staticmethod
    def _citations_from_hits(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
        citations: list[dict[str, Any]] = []
        for rank, hit in enumerate(hits[:4], start=1):
            citations.append(
                {
                    "source_type": hit.get("source_type", "document"),
                    "chunk_id": hit.get("chunk_id"),
                    "note_chunk_id": hit.get("note_chunk_id"),
                    "custom_chunk_id": hit.get("custom_chunk_id"),
                    "attachment_chunk_id": hit.get("attachment_chunk_id"),
                    "document_id": hit.get("document_id"),
                    "course_id": hit.get("course_id"),
                    "course_name": hit.get("course_name") or "",
                    "document_title": hit.get("document_title") or "资料",
                    "snippet": hit.get("snippet") or snippet(hit.get("text", ""), 200),
                    "score": float(hit.get("score") or 0.0),
                    "rank": rank,
                }
            )
        return citations

    def prepare_chat(
        self,
        account_id: str,
        conversation_id: int,
        content: str,
        *,
        now: datetime | None = None,
        ip: str = "",
        attachment_ids: list[int] | None = None,
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, account_id)
        conversation = self._owned_conversation(account_id, conversation_id)
        workspace = self._owned_workspace(account_id, int(conversation["workspace_id"]))
        cleaned = str(content or "").strip()
        if not cleaned:
            raise ValidationFailed("Message must not be empty", rule="CHAT-01")
        if len(cleaned) > MAX_MESSAGE_CHARS:
            raise ValidationFailed(f"Message must be at most {MAX_MESSAGE_CHARS} characters", rule="CHAT-01")
        timestamp = now or self.clock.now()
        history_rows = self.repository.list_recent_messages(conversation_id, 10)
        history = [
            {"role": row["role"], "content": row["content"]}
            for row in history_rows
            if row["role"] in {"user", "assistant"}
        ]
        attach_meta = self.resolve_attachment_meta(conversation_id, attachment_ids)
        user_message_id = self.repository.insert_message(
            conversation_id,
            role="user",
            content=cleaned,
            mode="",
            meta={"attachments": attach_meta} if attach_meta else {},
            now=timestamp,
        )
        title = conversation["title"]
        if title in {"", "新对话"}:
            title = snippet(cleaned, 24)[:28] or "新对话"
        self.repository.update_conversation(conversation_id, title=title, now=timestamp)
        self.audit.write(
            actor_id=account_id,
            actor_role=profile.role.value,
            action="chat.message",
            target_type="conversation",
            target_id=str(conversation_id),
            details={"workspace_id": int(workspace["id"])},
            ip=ip,
            now=timestamp,
        )
        base = {
            "conversation": self._conversation_dict(self.repository.get_conversation(conversation_id)),
            "workspace": self._workspace_dict(workspace),
            "history": history,
            "user_message_id": user_message_id,
            "question": cleaned,
            "title": title,
        }
        teacher_course = self._teacher_course_for_workspace(account_id, profile, int(workspace["id"]))
        if teacher_course is not None:
            if is_assignment_grade_intent(cleaned):
                return self.teacher_grade_reply(
                    account_id, profile, conversation, workspace, teacher_course, cleaned, timestamp,
                    base=base, ip=ip,
                )
            if is_assignment_generate_intent(cleaned):
                return self.teacher_generate_assignment(
                    account_id, profile, conversation, workspace, teacher_course, cleaned, timestamp,
                    base=base, ip=ip,
                )
            if is_lecture_intent(cleaned):
                return self.teacher_generate_lecture(
                    account_id, profile, conversation, workspace, teacher_course, cleaned, timestamp,
                    base=base, ip=ip,
                )
        if is_timetable_question(cleaned) and bool(workspace["include_timetable"]):
            term_row = self.repository.get_academic_term(account_id)
            bell_row = self.repository.get_bell_schedule(account_id)
            term = self._term_dict(term_row) if term_row else None
            bell = self._bell_dict(bell_row) if bell_row else None
            info_answer = answer_schedule_info(cleaned, term=term, bell=bell, now=timestamp)
            if info_answer is not None:
                return {
                    **base,
                    "route": "timetable",
                    "mode": "timetable",
                    "direct_answer": info_answer,
                    "citations": [],
                    "meta": {
                        "tool": "schedule_info",
                        "term_configured": term is not None,
                        "bell_configured": bell is not None,
                    },
                }
            target = resolve_target(cleaned, timestamp)
            entries = [dict(row) for row in self.repository.list_timetable(account_id)]
            if term is not None:
                week_info = term_week_info(term, target["date"])
                week_no = week_info.get("week")
                max_week = int(term["total_weeks"])
            else:
                week_info = {"phase": "unconfigured", "week": None}
                week_no = None
                max_week = 30
            phase = week_info.get("phase")
            if target["scope"] == "week":
                answer = format_week_answer(
                    entries, target, term=term, week_info=week_info, bell=bell
                )
                if phase in {"before", "ended"}:
                    entry_count = 0
                elif week_no is None:
                    entry_count = len(entries)
                else:
                    entry_count = sum(
                        1
                        for entry in entries
                        if week_matches(entry.get("weeks") or "", int(week_no), max_week=max_week)
                    )
                meta = {
                    "tool": "timetable_week",
                    "label": target["label"],
                    "weekday": target["weekday"],
                    "date": target["date"].isoformat(),
                    "week": week_no,
                    "week_phase": phase,
                    "week_configured": term is not None,
                    "bell_configured": bell is not None,
                    "entries": entry_count,
                }
            else:
                matched = (
                    []
                    if phase in {"before", "ended"}
                    else filter_day_entries(
                        entries,
                        weekday=target["weekday"],
                        question=cleaned,
                        week_no=week_no,
                        max_week=max_week,
                    )
                )
                answer = format_timetable_answer(
                    matched, target, term=term, week_info=week_info, bell=bell
                )
                meta = {
                    "tool": "timetable",
                    "label": target["label"],
                    "weekday": target["weekday"],
                    "date": target["date"].isoformat(),
                    "week": week_no,
                    "week_phase": phase,
                    "week_configured": term is not None,
                    "bell_configured": bell is not None,
                    "entries": len(matched),
                }
            return {
                **base,
                "route": "timetable",
                "mode": "timetable",
                "direct_answer": answer,
                "citations": [],
                "meta": meta,
            }
        embedding_provider = self.provider_runtime(account_id, "embedding")
        chat_provider = self.provider_runtime(account_id, "chat")
        if embedding_provider is None or chat_provider is None:
            missing = []
            if embedding_provider is None:
                missing.append("embedding")
            if chat_provider is None:
                missing.append("chat")
            names = {"embedding": "向量模型（Embedding）", "chat": "对话模型（Chat）"}
            answer = (
                "请先在「设置」中配置"
                + "、".join(names[item] for item in missing)
                + "服务，保存并设为默认后再开始提问。"
            )
            return {
                **base,
                "route": "setup_required",
                "mode": "setup_required",
                "direct_answer": answer,
                "citations": [],
                "meta": {"missing": missing},
            }
        retrieval = self.retrieve(
            account_id, int(workspace["id"]), cleaned, now=timestamp, conversation_id=conversation_id
        )
        hits = retrieval["hits"]
        if not hits:
            return {
                **base,
                "route": "rag",
                "mode": "refused",
                "direct_answer": REFUSAL_TEXT,
                "citations": [],
                "meta": {"refused": True, "reason": "insufficient_evidence", "rerank_used": retrieval.get("rerank_used", False)},
            }
        courses = self.repository.workspace_courses(int(workspace["id"]))
        custom_courses = self.repository.workspace_custom_courses(int(workspace["id"]))
        messages = build_rag_messages(
            cleaned,
            hits[:5],
            history=history,
            workspace_name=workspace["name"],
            course_names=[row["name"] for row in courses]
            + [row["name"] for row in custom_courses],
        )
        return {
            **base,
            "route": "rag",
            "mode": "rag",
            "messages": messages,
            "chat_provider": chat_provider,
            "citations": self._citations_from_hits(hits),
            "meta": {
                "rerank_used": retrieval.get("rerank_used", False),
                "hit_count": len(hits),
                "embedding_provider": embedding_provider["name"],
            },
        }

    def finalize_turn(
        self,
        account_id: str,
        conversation_id: int,
        *,
        content: str,
        mode: str,
        meta: dict[str, Any] | None,
        citations: list[dict[str, Any]],
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        self._owned_conversation(account_id, conversation_id)
        timestamp = now or self.clock.now()
        message_id = self.repository.insert_message(
            conversation_id,
            role="assistant",
            content=content,
            mode=mode,
            meta=meta or {},
            now=timestamp,
        )
        for index, citation in enumerate(citations, start=1):
            self.repository.insert_message_citation(
                message_id,
                chunk_id=citation.get("chunk_id"),
                note_chunk_id=citation.get("note_chunk_id"),
                custom_chunk_id=citation.get("custom_chunk_id"),
                attachment_chunk_id=citation.get("attachment_chunk_id"),
                document_id=citation.get("document_id"),
                course_id=citation.get("course_id"),
                course_name=citation.get("course_name") or "",
                source_type=citation.get("source_type") or "document",
                document_title=citation.get("document_title") or "资料",
                snippet=citation.get("snippet") or "",
                score=float(citation.get("score") or 0.0),
                rank=int(citation.get("rank") or index),
            )
        self.repository.update_conversation(conversation_id, now=timestamp)
        return {
            "id": message_id,
            "conversation_id": conversation_id,
            "role": "assistant",
            "content": content,
            "mode": mode,
            "meta": meta or {},
            "citations": citations,
            "created_at": fmt_ts(timestamp),
            "title": self.repository.get_conversation(conversation_id)["title"],
        }
