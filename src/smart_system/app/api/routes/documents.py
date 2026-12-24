"""HTTP routes for course documents (stage 4)."""

from __future__ import annotations

import re
from datetime import datetime
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, Request, UploadFile
from fastapi.responses import JSONResponse, Response

from ....core.auth.models import AuthSession
from ....core.http.deps import client_ip, get_session, read_engine, write_engine
from ....core.http.responses import render, success
from ...domain.engine.app_engine import AppEngine
from ...integrations.file_parser import MAX_ATTACHMENT_BYTES
from ...service.course_files import CourseFileService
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


@router.post(
    "/courses/{course_id}/documents/file",
    status_code=201,
    summary="Upload a courseware file (PDF / Word / PPT / Excel / text / media) for review",
)
def upload_course_document_file(
    course_id: int,
    request: Request,
    file: UploadFile = File(...),
    title: str = Form(default=""),
    session: AuthSession = Depends(get_session),
) -> JSONResponse:
    try:
        data = file.file.read(MAX_ATTACHMENT_BYTES + 1)
    finally:
        try:
            file.file.close()
        except Exception:
            pass
    service = CourseFileService(request.app.state.ctx)
    result = service.upload(
        session.account.id,
        course_id,
        filename=file.filename or "课件",
        content_type=file.content_type or "",
        data=data,
        title=title,
        ip=client_ip(request),
    )
    return success(result, "课件已上传并解析，发布后学生可检索、预览和下载", status_code=201)


@router.get("/documents/{document_id}/download", summary="Download or preview a document (original file or generated text)")
def download_document(
    document_id: int,
    inline: int = Query(default=0, ge=0, le=1),
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> Response:
    payload = engine.get_document_download(session.account.id, document_id)
    filename = payload["filename"]
    fallback = re.sub(r"[^A-Za-z0-9._-]", "_", filename) or "document"
    disposition = "inline" if inline else "attachment"
    headers = {
        "Content-Disposition": f"{disposition}; filename=\"{fallback}\"; filename*=UTF-8''{quote(filename)}",
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "private, max-age=0, must-revalidate",
    }
    return Response(content=payload["content"], media_type=payload["mime"], headers=headers)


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
