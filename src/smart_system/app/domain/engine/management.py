"""Account, course and roster management use cases (stage 4).

账号来源：本地内核账号（``core_accounts``）+ 应用角色档案（``account_profiles``），
在同一个事务里创建并写审计；课程名册通过 ``course_members`` 维护。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from ....core.auth.service import create_account as create_kernel_account
from ....core.auth.service import get_account as get_kernel_account
from ....core.auth.service import normalize_account_id
from ....core.errors import Conflict, NotFound, ValidationFailed
from ....core.security import generate_initial_password
from ..content import ManagedAccount, fmt_ts
from ..models import AccountProfile, Course, Role, Visibility
from ..rules import ROSTER_MAX_ENTRIES, membership_error
from .access import (
    require_admin,
    require_course,
    require_manager,
    require_profile,
)


def _course_dict(course: Course) -> dict[str, Any]:
    return {
        "id": course.id,
        "code": course.code,
        "name": course.name,
        "term": course.term,
        "visibility": course.visibility.value,
        "schedule": course.schedule,
    }


def _account_dict(account: ManagedAccount) -> dict[str, Any]:
    return {
        "account_id": account.account_id,
        "role": account.role,
        "display_name": account.display_name,
        "status": account.status,
        "must_change_password": account.must_change_password,
        "created_at": fmt_ts(account.created_at) if account.created_at else None,
    }


class ManagementEngine:
    """账号与课程名册管理用例（阶段 4）。"""

    repository: Any
    audit: Any
    clock: Any

    # ------------------------------------------------------------------
    # 内部校验
    # ------------------------------------------------------------------
    def _admin_profile(self, account_id: str):
        profile = require_profile(self.repository, account_id)
        require_admin(profile)
        return profile

    @staticmethod
    def _clean_course_fields(
        code: Any, name: Any, term: Any, visibility: Any, schedule: Any = ""
    ) -> dict[str, str]:
        code_text = str(code or "").strip()
        name_text = str(name or "").strip()
        term_text = str(term or "").strip()
        schedule_text = str(schedule or "").strip()
        if not 1 <= len(code_text) <= 32:
            raise ValidationFailed("Course code must be 1-32 characters", rule="BR-17")
        if not 1 <= len(name_text) <= 120:
            raise ValidationFailed("Course name must be 1-120 characters")
        if not 1 <= len(term_text) <= 40:
            raise ValidationFailed("Course term must be 1-40 characters")
        if len(schedule_text) > 80:
            raise ValidationFailed("Course schedule must be 0-80 characters")
        allowed = {item.value for item in Visibility}
        if visibility not in allowed:
            raise ValidationFailed("Course visibility must be enrolled or public")
        return {
            "code": code_text,
            "name": name_text,
            "term": term_text,
            "visibility": str(visibility),
            "schedule": schedule_text,
        }

    # ------------------------------------------------------------------
    # 账号
    # ------------------------------------------------------------------
    def list_accounts(self, account_id: str) -> list[dict[str, Any]]:
        self._admin_profile(account_id)
        return [_account_dict(account) for account in self.repository.list_accounts()]

    def create_account(
        self,
        actor_id: str,
        *,
        account: str,
        role: str,
        display_name: str,
        password: str | None,
        must_change_password: bool,
        now: datetime | None,
        ip: str = "",
    ) -> dict[str, Any]:
        actor = self._admin_profile(actor_id)
        allowed_roles = {item.value for item in Role}
        if role not in allowed_roles:
            raise ValidationFailed("Account role must be student, teacher or admin")
        cleaned_display = str(display_name or "").strip()
        if not 1 <= len(cleaned_display) <= 64:
            raise ValidationFailed("Display name must be 1-64 characters")
        timestamp = now or self.clock.now()
        generated = not password
        if generated:
            password = generate_initial_password()
            must_change_password = True
        kernel_account = create_kernel_account(
            self.repository.connection,
            account,
            password,
            must_change_password=bool(must_change_password),
            now=timestamp,
        )
        self.repository.save_profile(
            AccountProfile(kernel_account.id, Role(role), cleaned_display), now=timestamp
        )
        self.audit.write(
            actor_id=actor_id,
            actor_role=actor.role.value,
            action="account.create",
            target_type="account",
            target_id=kernel_account.id,
            details={"role": role, "generated_password": generated},
            after={
                "account_id": kernel_account.id,
                "role": role,
                "display_name": cleaned_display,
                "must_change_password": bool(kernel_account.must_change_password),
            },
            ip=ip,
            now=timestamp,
        )
        return {
            "account_id": kernel_account.id,
            "role": role,
            "display_name": cleaned_display,
            "must_change_password": bool(kernel_account.must_change_password),
            "generated_password": generated,
            "initial_password": password if generated else None,
        }

    # ------------------------------------------------------------------
    # 课程
    # ------------------------------------------------------------------
    def create_course(
        self,
        actor_id: str,
        *,
        code: str,
        name: str,
        term: str,
        visibility: str,
        schedule: str = "",
        now: datetime | None,
        ip: str = "",
    ) -> dict[str, Any]:
        actor = self._admin_profile(actor_id)
        cleaned = self._clean_course_fields(code, name, term, visibility, schedule)
        if self.repository.get_course_by_code(cleaned["code"]) is not None:
            raise Conflict("Course code already exists", rule="BR-17")
        timestamp = now or self.clock.now()
        course = self.repository.insert_course(
            cleaned["code"],
            cleaned["name"],
            cleaned["term"],
            cleaned["visibility"],
            cleaned["schedule"],
        )
        self.audit.write(
            actor_id=actor_id,
            actor_role=actor.role.value,
            action="course.create",
            target_type="course",
            target_id=str(course.id),
            after=_course_dict(course),
            ip=ip,
            now=timestamp,
        )
        return _course_dict(course)

    def update_course(
        self,
        actor_id: str,
        *,
        course_id: int,
        name: str | None,
        term: str | None,
        visibility: str | None,
        schedule: str | None = None,
        now: datetime | None,
        ip: str = "",
    ) -> dict[str, Any]:
        actor = self._admin_profile(actor_id)
        course = require_course(self.repository, course_id)
        cleaned = self._clean_course_fields(
            course.code,
            name if name is not None else course.name,
            term if term is not None else course.term,
            visibility if visibility is not None else course.visibility.value,
            schedule if schedule is not None else course.schedule,
        )
        updated = Course(
            course.id,
            course.code,
            cleaned["name"],
            cleaned["term"],
            Visibility(cleaned["visibility"]),
            cleaned["schedule"],
        )
        self.repository.update_course(updated)
        self.audit.write(
            actor_id=actor_id,
            actor_role=actor.role.value,
            action="course.update",
            target_type="course",
            target_id=str(course.id),
            before=_course_dict(course),
            after=_course_dict(updated),
            ip=ip,
            now=now or self.clock.now(),
        )
        return _course_dict(updated)

    # ------------------------------------------------------------------
    # 名册
    # ------------------------------------------------------------------
    def list_members(self, actor_id: str, course_id: int) -> list[dict[str, Any]]:
        profile = require_profile(self.repository, actor_id)
        course = require_course(self.repository, course_id)
        require_manager(self.repository, actor_id, profile, course)
        rows = self.repository.list_members(course_id)
        return [
            {
                "account_id": row.account_id,
                "relation": row.relation,
                "display_name": row.display_name,
                "role": row.role,
                "status": row.status,
            }
            for row in rows
        ]

    def add_member(
        self,
        actor_id: str,
        *,
        course_id: int,
        account_id: str,
        relation: str,
        now: datetime | None,
        ip: str = "",
    ) -> dict[str, Any]:
        actor = require_profile(self.repository, actor_id)
        course = require_course(self.repository, course_id)
        require_manager(self.repository, actor_id, actor, course)
        normalized = normalize_account_id(account_id)
        if not normalized:
            raise ValidationFailed("Account id must not be empty")
        member_profile = self.repository.get_profile(normalized)
        if member_profile is None:
            if get_kernel_account(self.repository.connection, normalized) is None:
                raise NotFound("Account not found")
            raise ValidationFailed("Account has no business profile and cannot join a course", rule="BR-12")
        error = membership_error(relation, member_profile.role)
        if error:
            raise ValidationFailed(error, rule="BR-12")
        if not self.repository.add_member(course_id, normalized, relation):
            raise Conflict("Membership already exists", rule="BR-12")
        timestamp = now or self.clock.now()
        self.audit.write(
            actor_id=actor_id,
            actor_role=actor.role.value,
            action="member.add",
            target_type="course",
            target_id=str(course_id),
            details={"account_id": normalized, "relation": relation},
            ip=ip,
            now=timestamp,
        )
        return {
            "course_id": course_id,
            "account_id": normalized,
            "relation": relation,
            "display_name": member_profile.display_name,
        }

    def remove_member(
        self,
        actor_id: str,
        *,
        course_id: int,
        account_id: str,
        relation: str,
        now: datetime | None,
        ip: str = "",
    ) -> dict[str, Any]:
        actor = require_profile(self.repository, actor_id)
        course = require_course(self.repository, course_id)
        require_manager(self.repository, actor_id, actor, course)
        normalized = normalize_account_id(account_id)
        if relation not in {"student", "teacher"}:
            raise ValidationFailed("Course relation must be student or teacher")
        if not self.repository.remove_member(course_id, normalized, relation):
            raise NotFound("Membership not found")
        self.audit.write(
            actor_id=actor_id,
            actor_role=actor.role.value,
            action="member.remove",
            target_type="course",
            target_id=str(course_id),
            details={"account_id": normalized, "relation": relation},
            ip=ip,
            now=now or self.clock.now(),
        )
        return {"course_id": course_id, "account_id": normalized, "relation": relation, "removed": True}

    def import_roster(
        self,
        actor_id: str,
        *,
        course_id: int,
        entries: list[dict[str, Any]],
        now: datetime | None,
        ip: str = "",
    ) -> dict[str, Any]:
        """Batch roster import: atomic validation, idempotent for existing rows."""

        actor = require_profile(self.repository, actor_id)
        course = require_course(self.repository, course_id)
        require_manager(self.repository, actor_id, actor, course)
        if not entries:
            raise ValidationFailed("Roster must contain at least one entry")
        if len(entries) > ROSTER_MAX_ENTRIES:
            raise ValidationFailed(f"Roster must contain at most {ROSTER_MAX_ENTRIES} entries")

        problems: list[dict[str, Any]] = []
        unique: list[tuple[str, str]] = []
        seen: set[tuple[str, str]] = set()
        for index, entry in enumerate(entries):
            normalized = normalize_account_id(str(entry.get("account_id") or ""))
            relation = str(entry.get("relation") or "")
            if not normalized:
                problems.append({"index": index, "field": "account_id", "message": "Account id must not be empty"})
                continue
            if relation not in {"student", "teacher"}:
                problems.append(
                    {"index": index, "field": "relation", "message": "Course relation must be student or teacher"}
                )
                continue
            profile = self.repository.get_profile(normalized)
            if profile is None:
                problems.append(
                    {"index": index, "account_id": normalized, "message": "Account or business profile not found"}
                )
                continue
            error = membership_error(relation, profile.role)
            if error:
                problems.append({"index": index, "account_id": normalized, "message": error})
                continue
            key = (normalized, relation)
            if key not in seen:
                seen.add(key)
                unique.append(key)
        if problems:
            raise ValidationFailed(
                "Roster contains invalid entries",
                code="ROSTER_INVALID",
                rule="BR-12",
                details={"errors": problems[:20]},
            )

        timestamp = now or self.clock.now()
        added = 0
        skipped = 0
        for account_id, relation in unique:
            if self.repository.add_member(course_id, account_id, relation):
                added += 1
            else:
                skipped += 1
        self.audit.write(
            actor_id=actor_id,
            actor_role=actor.role.value,
            action="roster.import",
            target_type="course",
            target_id=str(course_id),
            details={"added": added, "skipped": skipped, "total": len(unique)},
            ip=ip,
            now=timestamp,
        )
        return {"course_id": course_id, "added": added, "skipped": skipped, "total": len(unique)}
