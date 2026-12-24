"""HTTP routes for course-grounded quizzes and wrong-answer book."""

from __future__ import annotations

from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ....core.auth.models import AuthSession
from ....core.http.deps import client_ip, get_session, read_engine, write_engine
from ....core.http.responses import success
from ...domain.engine.app_engine import AppEngine

router = APIRouter(tags=["quizzes"])


class QuizGenerateIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    workspace_id: int = Field(ge=1)
    topic: str = Field(default="", max_length=80)
    count: int = Field(default=4, ge=3, le=5)


class QuizSubmitIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    answers: list[int | None] = Field(min_length=1, max_length=10)


@router.post("/quizzes/generate", status_code=201, summary="Generate a quiz from Agent materials")
def generate_quiz(
    payload: QuizGenerateIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.generate_quiz(
        session.account.id,
        workspace_id=payload.workspace_id,
        topic=payload.topic,
        count=payload.count,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "课程自测已生成", status_code=201)


@router.get("/quizzes", summary="List my quizzes")
def list_quizzes(
    workspace_id: int | None = Query(default=None, ge=1),
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(
        engine.list_quizzes(session.account.id, workspace_id=workspace_id)
    )


@router.post("/quizzes/{quiz_id}/submit", summary="Submit answers and grade the quiz")
def submit_quiz(
    quiz_id: int,
    payload: QuizSubmitIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.submit_quiz(
        session.account.id,
        quiz_id,
        list(payload.answers),
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "已判分")


@router.get("/quizzes/wrongs", summary="Wrong-answer book from past attempts")
def quiz_wrongs(
    workspace_id: int | None = Query(default=None, ge=1),
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.quiz_wrongs(session.account.id, workspace_id=workspace_id))
