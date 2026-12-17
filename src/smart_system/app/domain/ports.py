"""Read operations used by the course listing use case."""

from typing import Protocol

from .models import AccountProfile, Course, Role


class CourseRepository(Protocol):
    def get_profile(self, account_id: str) -> AccountProfile | None: ...

    def list_courses(self) -> list[Course]: ...

    def member_course_ids(self, account_id: str, relation: Role) -> set[int]: ...
