"""Course visibility and application account profiles."""

from dataclasses import dataclass
from enum import StrEnum


class Role(StrEnum):
    STUDENT = "student"
    TEACHER = "teacher"
    ADMIN = "admin"


class Visibility(StrEnum):
    ENROLLED = "enrolled"
    PUBLIC = "public"


@dataclass(frozen=True, slots=True)
class Course:
    id: int
    code: str
    name: str
    term: str
    visibility: Visibility
    schedule: str = ""


@dataclass(frozen=True, slots=True)
class AccountProfile:
    account_id: str
    role: Role
    display_name: str
