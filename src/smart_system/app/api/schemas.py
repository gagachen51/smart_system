"""HTTP response contracts for the course catalog."""

from typing import Literal

from pydantic import BaseModel, ConfigDict

from ..domain.models import Visibility


class CourseOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    term: str
    visibility: Visibility
    schedule: str = ""


class CourseList(BaseModel):
    courses: list[CourseOut]


class CourseListResponse(BaseModel):
    ok: Literal[True] = True
    data: CourseList
    message: str = "OK"
