"""Shared access checks for the stage-4 use cases.

纯规则集中在 ``rules.py``；这里只负责把仓储读到的当前数据交给规则并抛出统一错误。
"""

from __future__ import annotations

from typing import Any

from ....core.errors import Forbidden, NotFound
from ..models import AccountProfile, Course, Role
from ..rules import can_manage_course, can_view_course


def require_profile(repository: Any, account_id: str) -> AccountProfile:
    """PR-03: an account without a business profile cannot use business APIs."""

    profile = repository.get_profile(account_id)
    if profile is None:
        raise Forbidden("This account has no course access profile", rule="PR-03")
    return profile


def require_admin(profile: AccountProfile) -> None:
    """PR-04: account and course administration is administrator-only."""

    if profile.role != Role.ADMIN:
        raise Forbidden("Only administrators can perform this action", rule="PR-04")


def require_course(repository: Any, course_id: int) -> Course:
    course = repository.get_course(course_id)
    if course is None:
        raise NotFound("Course not found")
    return course


def require_visible_course(
    repository: Any, account_id: str, profile: AccountProfile, course: Course
) -> None:
    """BR-11: course content requires membership (students must join; admin sees all)."""

    if profile.role == Role.ADMIN:
        return
    member_ids = repository.member_course_ids(account_id, profile.role)
    if not can_view_course(profile.role, course.visibility, course.id in member_ids):
        raise Forbidden("This account cannot access the course", rule="BR-11")


def is_course_teacher(repository: Any, account_id: str, profile: AccountProfile, course: Course) -> bool:
    return profile.role == Role.TEACHER and repository.is_member(course.id, account_id, Role.TEACHER)


def is_manager(repository: Any, account_id: str, profile: AccountProfile, course: Course) -> bool:
    return can_manage_course(profile.role, is_course_teacher(repository, account_id, profile, course))


def require_manager(
    repository: Any, account_id: str, profile: AccountProfile, course: Course
) -> bool:
    """PR-04/PR-05: administrators manage every course, teachers only their own."""

    teacher = is_course_teacher(repository, account_id, profile, course)
    if not can_manage_course(profile.role, teacher):
        rule = "PR-05" if profile.role == Role.TEACHER else "PR-04"
        raise Forbidden(
            "Course content management requires an administrator or the course teacher",
            rule=rule,
        )
    return teacher
