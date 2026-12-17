"""HTTP routes for course documents (stage 4)."""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from ....core.auth.models import AuthSession
from ....core.http.deps import client_ip, get_session, read_engine, write_engine
from ....core.http.responses import render, success
from ...domain.engine.app_engine import AppEngine
from ..schemas_content import (
    DocumentCreateIn,
    DocumentOfflineIn,
    DocumentReviewIn,
)

router = APIRouter(tags=["documents"])


@router.get("/courses/{course_id}/documents", summary="List visible documents of a course")
def list_course_documents(
    course_id: int,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.list_documents(session.account.id, course_id))


@router.post(
    "/courses/{course_id}/documents",
    status_code=201,
    summary="Upload a course document for review",
)
def upload_course_document(
    course_id: int,
    payload: DocumentCreateIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.create_document(
        session.account.id,
        course_id=course_id,
        title=payload.title,
        doc_type=payload.doc_type,
        content=payload.content,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "Document stored", status_code=201)


@router.post("/documents/purge", summary="Purge documents past their retention date")
def purge_expired_documents(
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.purge_expired_documents(
        session.account.id, now=datetime.now(), ip=client_ip(request)
    )
    return success(data, "Expired documents purged")


@router.get("/documents/{document_id}", summary="Read a document")
def read_document(
    document_id: int,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.get_document(session.account.id, document_id))


@router.post("/documents/{document_id}/retry", summary="Retry processing a failed document")
def retry_document(
    document_id: int,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    result = engine.retry_document(
        session.account.id, document_id=document_id, now=datetime.now(), ip=client_ip(request)
    )
    return render(result)


@router.post("/documents/{document_id}/review", summary="Approve or reject a pending document")
def review_document(
    document_id: int,
    payload: DocumentReviewIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.review_document(
        session.account.id,
        document_id=document_id,
        decision=payload.decision,
        reason=payload.reason,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "Document reviewed")


@router.post("/documents/{document_id}/offline", summary="Take a published document offline")
def offline_document(
    document_id: int,
    payload: DocumentOfflineIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.offline_document(
        session.account.id,
        document_id=document_id,
        reason=payload.reason,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "Document taken offline")
