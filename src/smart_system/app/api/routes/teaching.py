"""HTTP routes for teacher self-service courses and student course joining."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ....core.auth.models import AuthSession
from ....core.http.deps import client_ip, get_session, read_engine, write_engine
from ....core.http.responses import success
from ...domain.engine.app_engine import AppEngine

router = APIRouter(tags=["teaching"])


class TeachingCourseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(min_length=1, max_length=32)
    name: str = Field(min_length=1, max_length=120)
    term: str = Field(min_length=1, max_length=40)
    visibility: Literal["enrolled", "public"] = "enrolled"


class JoinCourseIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    code: str = Field(default="", max_length=32)
    course_id: int | None = Field(default=None, ge=1)


@router.get("/teaching/courses", summary="Courses I teach (teacher workbench)")
def list_teaching_courses(
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.list_teaching_courses(session.account.id))


@router.post(
    "/teaching/courses",
    status_code=201,
    summary="Open a new course as a teacher",
)
def create_teaching_course(
    payload: TeachingCourseIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.create_teaching_course(
        session.account.id,
        code=payload.code,
        name=payload.name,
        term=payload.term,
        visibility=payload.visibility,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "课程已开设，可复制邀请码发给学生", status_code=201)


@router.post("/courses/join", summary="Join a public course or redeem an invite code")
def join_course(
    payload: JoinCourseIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.join_course(
        session.account.id,
        code=payload.code,
        course_id=payload.course_id,
        now=datetime.now(),
        ip=client_ip(request),
    )
    message = "已加入课程" if not data["already_member"] else "你已经是这门课的成员"
    return success(data, message)
