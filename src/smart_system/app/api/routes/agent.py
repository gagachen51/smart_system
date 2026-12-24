"""Agent settings, workspace, timetable, conversation and chat SSE routes."""

from __future__ import annotations

import re
from datetime import datetime

from fastapi import APIRouter, Depends, File, Request, UploadFile
from fastapi.responses import JSONResponse, StreamingResponse

from ....core.auth.models import AuthSession
from ....core.errors import ValidationFailed
from ....core.http.deps import client_ip, get_session, read_engine, write_engine
from ....core.http.responses import success
from ...domain.engine.app_engine import AppEngine
from ...integrations.file_parser import MAX_ATTACHMENT_BYTES
from ...service.agent import AgentService
from ...service.attachments import AttachmentService
from ...service.timetable_import import MAX_IMPORT_BYTES, TimetableImportService
from ..schemas_agent import (
    ChatIn,
    ConversationCreateIn,
    ConversationUpdateIn,
    CustomCourseCreateIn,
    CustomCourseUpdateIn,
    NoteIn,
    OnboardingCompleteIn,
    ProviderCreateIn,
    ProviderUpdateIn,
    RegisterIn,
    TimetableBatchIn,
    TimetableIn,
    TimetableSettingsIn,
    TimetableTextIn,
    WorkspaceCreateIn,
    WorkspaceUpdateIn,
)

router = APIRouter(tags=["agent"])

SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "Connection": "keep-alive",
    "X-Accel-Buffering": "no",
}


# ---------------------------------------------------------------------------
# Public registration
# ---------------------------------------------------------------------------
_ACCOUNT_PATTERN = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.-]{2,31}$")


@router.post("/auth/register", status_code=201, summary="Register a student or teacher account")
def register(payload: RegisterIn, request: Request) -> JSONResponse:
    ctx = request.app.state.ctx
    account = payload.account.strip()
    if not _ACCOUNT_PATTERN.fullmatch(account):
        raise ValidationFailed("账号需为 3-32 位字母、数字、下划线、短横线或点号，且以字母或数字开头")
    display_name = payload.display_name.strip() or account
    created = ctx.create_account(
        account,
        payload.password,
        role=payload.role,
        display_name=display_name,
        must_change_password=False,
    )
    return success(
        {"account": created.id, "role": payload.role, "display_name": display_name},
        "注册成功，请使用账号密码登录",
        status_code=201,
    )


# ---------------------------------------------------------------------------
# Model provider settings
# ---------------------------------------------------------------------------
@router.get("/settings/providers", summary="List my model providers")
def list_providers(
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.list_providers(session.account.id))


@router.post("/settings/providers", status_code=201, summary="Create a model provider")
def create_provider(
    payload: ProviderCreateIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.create_provider(
        session.account.id,
        payload.model_dump(),
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "Provider created", status_code=201)


@router.put("/settings/providers/{provider_id}", summary="Update a model provider")
def update_provider(
    provider_id: int,
    payload: ProviderUpdateIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.update_provider(
        session.account.id,
        provider_id,
        payload.model_dump(exclude_unset=True),
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "Provider updated")


@router.delete("/settings/providers/{provider_id}", summary="Delete a model provider")
def delete_provider(
    provider_id: int,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    engine.delete_provider(
        session.account.id, provider_id, now=datetime.now(), ip=client_ip(request)
    )
    return success(None, "Provider deleted")


@router.post("/settings/providers/{provider_id}/test", summary="Test a model provider connection")
def test_provider(
    provider_id: int,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    return success(engine.test_provider(session.account.id, provider_id))


@router.get("/agent/status", summary="Agent readiness for current account")
def agent_status(
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    runtime = {
        kind: engine.provider_runtime(session.account.id, kind)
        for kind in ("chat", "embedding", "rerank")
    }
    missing = [kind for kind in ("chat", "embedding") if runtime[kind] is None]
    return success(
        {
            "ready": not missing,
            "missing": missing,
            "chat_configured": runtime["chat"] is not None,
            "embedding_configured": runtime["embedding"] is not None,
            "rerank_configured": runtime["rerank"] is not None,
            "embedding_source": (runtime["embedding"] or {}).get("source"),
            "rerank_source": (runtime["rerank"] or {}).get("source"),
        }
    )


# ---------------------------------------------------------------------------
# First-run onboarding tour state
# ---------------------------------------------------------------------------
@router.get("/onboarding", summary="Get onboarding tour state for current account")
def onboarding_state(
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.get_onboarding(session.account.id))


@router.post("/onboarding/complete", summary="Mark onboarding tour completed or skipped")
def complete_onboarding(
    payload: OnboardingCompleteIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.complete_onboarding(
        session.account.id,
        action=payload.action,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "新手导览状态已保存")


# ---------------------------------------------------------------------------
# Course library (official + user-created courses + timetable suggestions)
# ---------------------------------------------------------------------------
@router.get("/course-library", summary="My course library")
def course_library(
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.list_course_library(session.account.id))


@router.post("/custom-courses", status_code=201, summary="Create a custom course")
def create_custom_course(
    payload: CustomCourseCreateIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.create_custom_course(
        session.account.id,
        payload.model_dump(),
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "自定义课程已创建", status_code=201)


@router.put("/custom-courses/{course_id}", summary="Update a custom course")
def update_custom_course(
    course_id: int,
    payload: CustomCourseUpdateIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.update_custom_course(
        session.account.id,
        course_id,
        payload.model_dump(exclude_unset=True),
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "自定义课程已更新")


@router.delete("/custom-courses/{course_id}", summary="Delete a custom course")
def delete_custom_course(
    course_id: int,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    engine.delete_custom_course(
        session.account.id, course_id, now=datetime.now(), ip=client_ip(request)
    )
    return success(None, "自定义课程已删除")


# ---------------------------------------------------------------------------
# Workspaces
# ---------------------------------------------------------------------------
@router.get("/workspaces", summary="List my course workspaces (auto-creates default)")
def list_workspaces(
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    return success(
        engine.list_workspaces(session.account.id, now=datetime.now(), ip=client_ip(request))
    )


@router.post("/workspaces", status_code=201, summary="Create a course workspace")
def create_workspace(
    payload: WorkspaceCreateIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.create_workspace(
        session.account.id,
        name=payload.name,
        course_ids=payload.course_ids,
        custom_course_ids=payload.custom_course_ids,
        include_timetable=payload.include_timetable,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "Workspace created", status_code=201)


@router.put("/workspaces/{workspace_id}", summary="Update a course workspace")
def update_workspace(
    workspace_id: int,
    payload: WorkspaceUpdateIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.update_workspace(
        session.account.id,
        workspace_id,
        name=payload.name,
        course_ids=payload.course_ids,
        custom_course_ids=payload.custom_course_ids,
        include_timetable=payload.include_timetable,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "Workspace updated")


@router.delete("/workspaces/{workspace_id}", summary="Delete a course workspace")
def delete_workspace(
    workspace_id: int,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    engine.delete_workspace(
        session.account.id, workspace_id, now=datetime.now(), ip=client_ip(request)
    )
    return success(None, "Workspace deleted")


@router.post("/workspaces/{workspace_id}/notes", status_code=201, summary="Add a personal note to a workspace")
def create_note(
    workspace_id: int,
    payload: NoteIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.create_note(
        session.account.id,
        workspace_id,
        title=payload.title,
        content=payload.content,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "Note added", status_code=201)


@router.put("/notes/{note_id}", summary="Update a personal note")
def update_note(
    note_id: int,
    payload: NoteIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.update_note(
        session.account.id,
        note_id,
        title=payload.title,
        content=payload.content,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "Note updated")


@router.delete("/notes/{note_id}", summary="Delete a personal note")
def delete_note(
    note_id: int,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    engine.delete_note(session.account.id, note_id, now=datetime.now(), ip=client_ip(request))
    return success(None, "Note deleted")


# ---------------------------------------------------------------------------
# Timetable
# ---------------------------------------------------------------------------
@router.get("/timetable", summary="List my timetable")
def list_timetable(
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.list_timetable(session.account.id))


@router.post("/timetable", status_code=201, summary="Add a timetable entry")
def create_timetable(
    payload: TimetableIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.create_timetable(
        session.account.id, payload.model_dump(), now=datetime.now(), ip=client_ip(request)
    )
    return success(data, "Timetable entry created", status_code=201)


@router.get("/timetable/settings", summary="Get academic term (校历) and bell schedule (作息时间) settings")
def get_timetable_settings(
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.get_timetable_settings(session.account.id, now=datetime.now()))


@router.put("/timetable/settings", summary="Update academic term and/or bell schedule settings")
def update_timetable_settings(
    payload: TimetableSettingsIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.save_timetable_settings(
        session.account.id,
        payload.model_dump(exclude_unset=True),
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "校历与作息设置已保存")


@router.put("/timetable/{entry_id}", summary="Update a timetable entry")
def update_timetable(
    entry_id: int,
    payload: TimetableIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.update_timetable(
        session.account.id, entry_id, payload.model_dump(), now=datetime.now(), ip=client_ip(request)
    )
    return success(data, "Timetable entry updated")


@router.delete("/timetable/{entry_id}", summary="Delete a timetable entry")
def delete_timetable(
    entry_id: int,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    engine.delete_timetable(session.account.id, entry_id, now=datetime.now(), ip=client_ip(request))
    return success(None, "Timetable entry deleted")


@router.post("/timetable/parse", summary="Parse timetable text into preview entries")
def parse_timetable_text(
    payload: TimetableTextIn,
    request: Request,
    session: AuthSession = Depends(get_session),
) -> JSONResponse:
    service = TimetableImportService(request.app.state.ctx)
    return success(service.parse_text(session.account.id, payload.text))


@router.post("/timetable/import", summary="Parse timetable image / Excel / CSV into preview entries")
def import_timetable_file(
    request: Request,
    file: UploadFile = File(...),
    session: AuthSession = Depends(get_session),
) -> JSONResponse:
    try:
        data = file.file.read(MAX_IMPORT_BYTES + 1)
    finally:
        try:
            file.file.close()
        except Exception:
            pass
    service = TimetableImportService(request.app.state.ctx)
    result = service.parse_file(
        session.account.id,
        filename=file.filename or "课表",
        content_type=file.content_type or "",
        data=data,
    )
    return success(result)


@router.post("/timetable/batch", status_code=201, summary="Import parsed timetable entries in batch")
def batch_timetable(
    payload: TimetableBatchIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.import_timetable(
        session.account.id,
        [item.model_dump() for item in payload.entries],
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, f"已导入 {data['count']} 条课程安排", status_code=201)


# ---------------------------------------------------------------------------
# Conversation attachments (files uploaded from the chat composer)
# ---------------------------------------------------------------------------
@router.post(
    "/conversations/{conversation_id}/attachments",
    status_code=201,
    summary="Upload a chat attachment (PDF / Word / PPT / Excel / TXT / audio / video)",
)
def upload_conversation_attachment(
    conversation_id: int,
    request: Request,
    file: UploadFile = File(...),
    session: AuthSession = Depends(get_session),
) -> JSONResponse:
    try:
        data = file.file.read(MAX_ATTACHMENT_BYTES + 1)
    finally:
        try:
            file.file.close()
        except Exception:
            pass
    service = AttachmentService(request.app.state.ctx)
    result = service.upload(
        session.account.id,
        conversation_id,
        filename=file.filename or "附件",
        content_type=file.content_type or "",
        data=data,
        ip=client_ip(request),
    )
    return success(result, "附件已解析并加入当前对话", status_code=201)


@router.get("/conversations/{conversation_id}/attachments", summary="List chat attachments of a conversation")
def list_conversation_attachments(
    conversation_id: int,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.list_attachments(session.account.id, conversation_id))


@router.delete("/conversations/{conversation_id}/attachments/{attachment_id}", summary="Delete a chat attachment")
def delete_conversation_attachment(
    conversation_id: int,
    attachment_id: int,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    engine.delete_attachment(
        session.account.id,
        conversation_id,
        attachment_id,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(None, "附件已删除")


# ---------------------------------------------------------------------------
# Conversations and chat streaming
# ---------------------------------------------------------------------------
@router.get("/conversations", summary="List my conversations")
def list_conversations(
    workspace_id: int | None = None,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.list_conversations(session.account.id, workspace_id))


@router.post("/conversations", status_code=201, summary="Create a conversation")
def create_conversation(
    payload: ConversationCreateIn,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.create_conversation(
        session.account.id, payload.workspace_id, title=payload.title, now=datetime.now()
    )
    return success(data, "Conversation created", status_code=201)


@router.put("/conversations/{conversation_id}", summary="Update a conversation")
def update_conversation(
    conversation_id: int,
    payload: ConversationUpdateIn,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.update_conversation(
        session.account.id,
        conversation_id,
        title=payload.title,
        workspace_id=payload.workspace_id,
        now=datetime.now(),
    )
    return success(data, "Conversation updated")


@router.delete("/conversations/{conversation_id}", summary="Delete a conversation")
def delete_conversation(
    conversation_id: int,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    engine.delete_conversation(session.account.id, conversation_id)
    return success(None, "Conversation deleted")


@router.get("/conversations/{conversation_id}/messages", summary="Conversation history with citations")
def list_messages(
    conversation_id: int,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.list_messages(session.account.id, conversation_id))


@router.post("/conversations/{conversation_id}/messages/stream", summary="Send a message and stream the reply (SSE)")
def stream_message(
    conversation_id: int,
    payload: ChatIn,
    request: Request,
    session: AuthSession = Depends(get_session),
):
    ctx = request.app.state.ctx
    service = AgentService(ctx)
    ip = client_ip(request)
    prepared = service.prepare(
        session.account.id, conversation_id, payload.content, ip=ip, attachment_ids=payload.attachment_ids
    )
    return StreamingResponse(
        service.stream(prepared, account_id=session.account.id, ip=ip),
        media_type="text/event-stream",
        headers=SSE_HEADERS,
    )
