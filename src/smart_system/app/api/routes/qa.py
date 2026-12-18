"""HTTP routes for retrieval and question answering (stage 4)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse

from ....core.auth.models import AuthSession
from ....core.http.deps import client_ip, get_session, read_engine, write_engine
from ....core.http.responses import success
from ...domain.engine.app_engine import AppEngine
from ...domain.rules import MAX_QUERY_CHARS, TOP_K_MAX
from ..schemas_content import AskIn

router = APIRouter(tags=["qa"])


@router.get("/courses/{course_id}/search", summary="Search published chunks of a course")
def search_course(
    course_id: int,
    q: str = Query(min_length=1, max_length=MAX_QUERY_CHARS),
    top_k: int | None = Query(default=None, ge=1, le=TOP_K_MAX),
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.search(session.account.id, course_id, q, top_k))


@router.post("/courses/{course_id}/qa", summary="Ask a course question")
def ask_course(
    course_id: int,
    payload: AskIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.ask(
        session.account.id,
        course_id=course_id,
        question=payload.question,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data)


@router.get("/courses/{course_id}/qa/history", summary="List my recent questions for a course")
def qa_history(
    course_id: int,
    limit: int = Query(default=20, ge=1, le=50),
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.history(session.account.id, course_id, limit))
