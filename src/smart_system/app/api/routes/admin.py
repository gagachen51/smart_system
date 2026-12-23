"""Administrator operations console endpoints."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from fastapi import APIRouter, Depends, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from ....core.auth.models import AuthSession
from ....core.http.deps import client_ip, get_session, read_engine, write_engine
from ....core.http.responses import success
from ...domain.engine.app_engine import AppEngine

router = APIRouter(prefix="/admin", tags=["admin"])


class AccountStatusIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    status: Literal["active", "disabled"]


@router.get("/overview", summary="Platform overview for administrators")
def overview(
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.admin_overview(session.account.id))


@router.get("/accounts", summary="List accounts with activity")
def accounts(
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success({"accounts": engine.admin_list_accounts(session.account.id)})


@router.post("/accounts/{account_id}/status", summary="Enable or disable an account")
def set_status(
    account_id: str,
    payload: AccountStatusIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.admin_set_account_status(
        session.account.id,
        account_id,
        payload.status,
        now=datetime.now(),
        ip=client_ip(request),
    )
    message = "账号已停用" if payload.status == "disabled" else "账号已启用"
    return success(data, message)


@router.post(
    "/accounts/{account_id}/reset-password", summary="Reset an account password"
)
def reset_password(
    account_id: str,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.admin_reset_account_password(
        session.account.id,
        account_id,
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "密码已重置，请将临时密码告知账号本人")


@router.get("/audit", summary="Recent audit events")
def audit(
    limit: int = Query(default=60, ge=1, le=200),
    q: str = Query(default="", max_length=80),
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(
        {"events": engine.admin_audit_logs(session.account.id, limit=limit, query=q)}
    )


@router.get("/knowledge", summary="Knowledge base and vector index snapshot")
def knowledge(
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.admin_knowledge(session.account.id))


@router.get("/models", summary="Model provider usage without credentials")
def models(
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.admin_models(session.account.id))


@router.get("/system", summary="Runtime status for operations")
def system(
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.admin_system(session.account.id))


class PlatformProviderIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)
    base_url: str = Field(min_length=8, max_length=500)
    api_key: str | None = Field(default=None, max_length=500)
    model: str = Field(min_length=1, max_length=120)
    provider_type: Literal["openai_compatible", "rerank_http"] | None = None
    extra: dict[str, Any] = Field(default_factory=dict)
    enabled: bool = True


@router.get(
    "/platform-providers",
    summary="Platform default retrieval models (embedding / rerank)",
)
def platform_providers(
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    return success(engine.admin_platform_providers(session.account.id))


@router.put(
    "/platform-providers/{kind}",
    summary="Configure a platform default embedding or rerank provider",
)
def save_platform_provider(
    kind: str,
    payload: PlatformProviderIn,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.admin_save_platform_provider(
        session.account.id,
        kind,
        payload.model_dump(exclude_none=True),
        now=datetime.now(),
        ip=client_ip(request),
    )
    return success(data, "平台默认模型已保存")


@router.post(
    "/platform-providers/{kind}/test",
    summary="Test the saved platform default provider",
)
def test_platform_provider(
    kind: str,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(read_engine),
) -> JSONResponse:
    result = engine.admin_test_platform_provider(session.account.id, kind)
    return success(result, "连接测试通过")


@router.delete(
    "/platform-providers/{kind}",
    summary="Remove a platform default provider",
)
def delete_platform_provider(
    kind: str,
    request: Request,
    session: AuthSession = Depends(get_session),
    engine: AppEngine = Depends(write_engine),
) -> JSONResponse:
    data = engine.admin_delete_platform_provider(
        session.account.id, kind, now=datetime.now(), ip=client_ip(request)
    )
    return success(data, "平台默认模型已移除")
