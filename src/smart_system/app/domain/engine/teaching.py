"""Teacher self-service courses and student course joining.

围绕「为什么学生不直接问 DeepSeek」：老师在本系统开课、发布课程资料，
学生用邀请码 / 公开课加入，把 DeepSeek 拿不到的校本课程内容沉淀进来。
"""

from __future__ import annotations

import secrets
from datetime import datetime
from typing import Any

from ....core.errors import Conflict, Forbidden, NotFound, ValidationFailed
from ..models import Role, Visibility
from .access import require_course, require_profile, require_visible_course

INVITE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


class TeachingEngine:
    repository: Any
    audit: Any
    clock: Any

    @staticmethod
    def _row_dict(row: Any) -> dict[str, Any]:
        return {
            "id": int(row["id"]),
            "code": row["code"],
            "name": row["name"],
            "term": row["term"],
            "visibility": row["visibility"],
            "invite_code": row["invite_code"] or "",
            "documents": int(row["documents"]),
            "published_documents": int(row["published_documents"]),
            "students": int(row["students"]),
        }

    def _generate_invite_code(self) -> str:
        for _ in range(20):
            code = "".join(secrets.choice(INVITE_ALPHABET) for _ in range(8))
            if self.repository.find_course_by_invite(code) is None:
                return code
        raise ValidationFailed("课程邀请码生成失败，请稍后重试")

    def list_teaching_courses(self, actor_id: str) -> dict[str, Any]:
        profile = require_profile(self.repository, actor_id)
        if profile.role not in (Role.TEACHER, Role.ADMIN):
            raise Forbidden("仅教师账号可以使用教师工作台", rule="PR-05")
        rows = self.repository.teaching_courses(
            None if profile.role == Role.ADMIN else actor_id
        )
        return {"courses": [self._row_dict(row) for row in rows]}

    def create_teaching_course(
        self,
        actor_id: str,
        *,
        code: str,
        name: str,
        term: str,
        visibility: str,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, actor_id)
        if profile.role != Role.TEACHER:
            raise Forbidden("仅教师账号可以自助开课", rule="PR-05")
        cleaned = self._clean_course_fields(code, name, term, visibility)
        if self.repository.get_course_by_code(cleaned["code"]) is not None:
            raise Conflict("Course code already exists", rule="BR-17")
        timestamp = now or self.clock.now()
        course = self.repository.insert_course(
            cleaned["code"], cleaned["name"], cleaned["term"], cleaned["visibility"]
        )
        self.repository.add_member(course.id, actor_id, "teacher")
        invite_code = self._generate_invite_code()
        self.repository.set_course_invite_code(course.id, invite_code)
        self.audit.write(
            actor_id=actor_id,
            actor_role=profile.role.value,
            action="course.create",
            target_type="course",
            target_id=str(course.id),
            details={"self_service": True, "visibility": cleaned["visibility"]},
            after={
                "id": course.id,
                "code": course.code,
                "name": course.name,
                "term": course.term,
                "visibility": course.visibility.value,
            },
            ip=ip,
            now=timestamp,
        )
        return {
            "id": int(course.id),
            "code": course.code,
            "name": course.name,
            "term": course.term,
            "visibility": course.visibility.value,
            "invite_code": invite_code,
            "documents": 0,
            "published_documents": 0,
            "students": 0,
        }

    def join_course(
        self,
        actor_id: str,
        *,
        code: str = "",
        course_id: int | None = None,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, actor_id)
        if profile.role != Role.STUDENT:
            raise Forbidden("仅学生账号可以加入课程", rule="PR-03")
        timestamp = now or self.clock.now()
        invite = str(code or "").strip().upper()
        if invite:
            row = self.repository.find_course_by_invite(invite)
            if row is None:
                raise NotFound("课程邀请码无效，请向老师确认后重试")
            course = require_course(self.repository, int(row["id"]))
        elif course_id is not None:
            course = require_course(self.repository, int(course_id))
            if course.visibility != Visibility.PUBLIC:
                raise Forbidden(
                    "该课程仅选课可见，请使用老师提供的邀请码加入", rule="BR-11"
                )
        else:
            raise ValidationFailed("请填写课程邀请码或选择一门公开课程")

        already = bool(self.repository.is_member(course.id, actor_id, "student"))
        if not already:
            self.repository.add_member(course.id, actor_id, "student")
            self.audit.write(
                actor_id=actor_id,
                actor_role=profile.role.value,
                action="course.join",
                target_type="course",
                target_id=str(course.id),
                details={"credit": "invite_code" if invite else "public"},
                ip=ip,
                now=timestamp,
            )
        return {
            "course": {
                "id": int(course.id),
                "code": course.code,
                "name": course.name,
                "term": course.term,
                "visibility": course.visibility.value,
            },
            "joined": True,
            "already_member": already,
        }


    # ------------------------------------------------------------------
    # Knowledge gap feedback loop (students -> teachers)
    # ------------------------------------------------------------------
    def submit_question_gap(
        self,
        actor_id: str,
        *,
        course_id: int,
        question: str,
        note: str = "",
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, actor_id)
        if profile.role != Role.STUDENT:
            raise Forbidden("仅学生账号可以反馈资料缺口", rule="PR-03")
        cleaned = str(question or "").strip()
        if not cleaned:
            raise ValidationFailed("请填写要反馈的问题")
        if len(cleaned) > 500:
            raise ValidationFailed("反馈的问题最多 500 字")
        clean_note = str(note or "").strip()
        if len(clean_note) > 300:
            raise ValidationFailed("补充说明最多 300 字")
        course = require_course(self.repository, int(course_id))
        require_visible_course(self.repository, actor_id, profile, course)
        timestamp = now or self.clock.now()
        existing = self.repository.find_open_gap(course.id, actor_id, cleaned)
        if existing is not None:
            return {
                "id": int(existing["id"]),
                "duplicate": True,
                "status": "open",
                "course_id": int(course.id),
                "course_name": course.name,
            }
        gap_id = self.repository.insert_question_gap(
            course.id, actor_id, cleaned, clean_note, timestamp
        )
        self.audit.write(
            actor_id=actor_id,
            actor_role=profile.role.value,
            action="gap.submit",
            target_type="question_gap",
            target_id=str(gap_id),
            details={"course_id": int(course.id)},
            ip=ip,
            now=timestamp,
        )
        return {
            "id": gap_id,
            "duplicate": False,
            "status": "open",
            "course_id": int(course.id),
            "course_name": course.name,
        }

    def list_teaching_gaps(self, actor_id: str) -> dict[str, Any]:
        profile = require_profile(self.repository, actor_id)
        if profile.role not in (Role.TEACHER, Role.ADMIN):
            raise Forbidden("仅教师账号可以查看资料缺口", rule="PR-05")
        rows = self.repository.list_teacher_gaps(
            None if profile.role == Role.ADMIN else actor_id
        )
        gaps = [
            {
                "id": int(row["id"]),
                "course_id": int(row["course_id"]),
                "course_name": row["course_name"],
                "course_code": row["course_code"],
                "student_id": row["student_id"],
                "student_name": row["student_name"] or row["student_id"],
                "question": row["question"],
                "note": row["note"],
                "status": row["status"],
                "created_at": row["created_at"],
                "resolved_at": row["resolved_at"],
            }
            for row in rows
        ]
        return {
            "gaps": gaps,
            "open_count": sum(1 for gap in gaps if gap["status"] == "open"),
        }

    def resolve_teaching_gap(
        self,
        actor_id: str,
        gap_id: int,
        *,
        now: datetime | None = None,
        ip: str = "",
    ) -> dict[str, Any]:
        profile = require_profile(self.repository, actor_id)
        if profile.role not in (Role.TEACHER, Role.ADMIN):
            raise Forbidden("仅教师账号可以处理资料缺口", rule="PR-05")
        row = self.repository.get_question_gap(int(gap_id))
        if row is None:
            raise NotFound("反馈记录不存在")
        if profile.role == Role.TEACHER and not self.repository.is_member(
            int(row["course_id"]), actor_id, "teacher"
        ):
            raise Forbidden("只能处理自己所授课程的资料缺口", rule="PR-05")
        timestamp = now or self.clock.now()
        if row["status"] != "resolved":
            self.repository.resolve_question_gap(int(gap_id), actor_id, timestamp)
            self.audit.write(
                actor_id=actor_id,
                actor_role=profile.role.value,
                action="gap.resolve",
                target_type="question_gap",
                target_id=str(gap_id),
                details={"course_id": int(row["course_id"])},
                ip=ip,
                now=timestamp,
            )
        return {"id": int(gap_id), "status": "resolved"}
