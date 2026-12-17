"""Authenticated course catalog endpoint."""

from fastapi import APIRouter, Depends

from ....core.auth.models import AuthSession
from ....core.http.deps import get_session, read_engine
from ...domain.engine.courses import CourseEngine
from ..schemas import CourseList, CourseListResponse, CourseOut

router = APIRouter(tags=["courses"])


@router.get("/courses", summary="List visible courses")
def list_courses(
    session: AuthSession = Depends(get_session),
    engine: CourseEngine = Depends(read_engine),
) -> CourseListResponse:
    courses = engine.list_visible_courses(session.account.id)
    return CourseListResponse(data=CourseList(courses=[CourseOut.model_validate(course) for course in courses]))
