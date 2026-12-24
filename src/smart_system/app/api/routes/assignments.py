"""HTTP routes for AI assignments (teacher Agent -> students -> teacher grading) and notifications."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ....core.auth.models import AuthSession
from ....core.http.deps import client_ip, get_session, read_engine, write_engine
from ....core.http.responses import success
from ...domain.engine.app_engine import AppEngine

router = APIRouter(tags=["assignments"])


class AssignmentAskIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    question: str = Field(min_length=1, max_length=500)
    question_index: int | None = Field(default=None, ge=0, le=100)


class AssignmentSubmitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answers: list[Any] = Field(default_factory=list, max_length=60)


@router.get("/assignments", summary="List assignments (students: published of joined courses; teachers: my assignments)")
def list_assignments(
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.list_assignments(session.account.id))


@router.get("/assignments/{assignment_id}", summary="Assignment detail (student: questions + my attempt; teacher: full + attempts)")
def get_assignment(
    assignment_id: int,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.get_assignment_detail(session.account.id, assignment_id))


@router.post("/assignments/{assignment_id}/publish", summary="Teacher: publish an assignment and notify enrolled students")
def publish_assignment(
    assignment_id: int,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.publish_assignment(
        session.account.id, assignment_id, now=datetime.now(), ip=client_ip(request)
    )
    if data.get("already_published"):
        return success(data, "这份作业已经发布过了")
    return success(data, f"作业已发布，已通知 {data.get('notified', 0)} 名学生")


@router.post("/assignments/{assignment_id}/ask", summary="Student: ask the course Agent a question while working on the assignment")
def ask_assignment_agent(
    assignment_id: int,
    payload: AssignmentAskIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.ask_assignment_agent(
        session.account.id,
        assignment_id,
        question=payload.question,
        question_index=payload.question_index,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "已记录本次 Agent 使用")


@router.post("/assignments/{assignment_id}/submit", summary="Student: submit answers (objective auto-graded; short answers await teacher Agent grading)")
def submit_assignment(
    assignment_id: int,
    payload: AssignmentSubmitIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.submit_assignment(
        session.account.id,
        assignment_id,
        list(payload.answers),
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, data.get("message") or "作业已提交", status_code=201)


@router.post("/assignments/{assignment_id}/grade", summary="Teacher: grade submissions, aggregate wrong answers and generate a report")
def grade_assignment(
    assignment_id: int,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.grade_assignment(
        session.account.id, assignment_id, now=datetime.now(), ip=client_ip(request)
    )
    return success(data, f"已批改 {data.get('graded', 0)} 份并生成讲解报告")


@router.get("/notifications", summary="List my in-app notifications (assignments, submissions)")
def list_notifications(
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.list_notifications(session.account.id))


@router.post("/notifications/{notification_id}/read", summary="Mark one notification as read")
def mark_notification_read(
    notification_id: int,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    return success(engine.mark_notification_read(session.account.id, notification_id))


@router.post("/notifications/read-all", summary="Mark all my notifications as read")
def mark_all_notifications_read(
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    return success(engine.mark_all_notifications_read(session.account.id))
