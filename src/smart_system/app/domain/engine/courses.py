"""Course listing within a single read transaction."""

from ....core.errors import Forbidden
from ..models import Course, Role
from ..ports import CourseRepository
from ..rules import can_view_course


class CourseEngine:
    def __init__(self, repository: CourseRepository) -> None:
        self.repository = repository

    def list_visible_courses(self, account_id: str) -> list[Course]:
        profile = self.repository.get_profile(account_id)
        if profile is None:
            raise Forbidden("This account has no course access profile", rule="PR-03")

        member_ids = set()
        if profile.role != Role.ADMIN:
            member_ids = self.repository.member_course_ids(account_id, profile.role)
        return [
            course
            for course in self.repository.list_courses()
            if can_view_course(profile.role, course.visibility, course.id in member_ids)
        ]
