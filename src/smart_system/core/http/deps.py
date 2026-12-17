"""FastAPI dependencies: session, actor, transaction-scoped engine."""

from __future__ import annotations

from typing import Iterator

from fastapi import Depends, Request

from ..auth.models import AuthSession
from ..errors import Forbidden, Unauthenticated
from ..types import Actor
from ..runtime.container import AppContext

_PASSWORD_CHANGE_ALLOWED = frozenset(
    {"/api/auth/me", "/api/auth/change-password", "/api/auth/logout"}
)


def get_context(request: Request) -> AppContext:
    return request.app.state.ctx


def get_session(request: Request, ctx: AppContext = Depends(get_context)) -> AuthSession:
    token = request.cookies.get(ctx.settings.cookie_name)
    session = ctx.auth.authenticate(token)
    if session is None:
        raise Unauthenticated("Login session has expired")
    path = request.url.path.rstrip("/") or "/"
    if (
        session.account.must_change_password
        and path not in _PASSWORD_CHANGE_ALLOWED
    ):
        raise Forbidden(
            "Password change is required before accessing business APIs",
            code="PASSWORD_CHANGE_REQUIRED",
        )
    return session


def get_actor(
    session: AuthSession = Depends(get_session),
    ctx: AppContext = Depends(get_context),
) -> Actor:
    return ctx.resolve_actor(session.account)


def client_ip(request: Request) -> str:
    settings = request.app.state.ctx.settings
    if settings.trust_proxy:
        forwarded = request.headers.get("X-Forwarded-For", "")
        if forwarded:
            return forwarded.split(",")[0].strip()
    return request.client.host if request.client else ""


def write_engine(request: Request) -> Iterator[object]:
    ctx: AppContext = request.app.state.ctx
    with ctx.engine(write=True) as engine:
        yield engine


def read_engine(request: Request) -> Iterator[object]:
    ctx: AppContext = request.app.state.ctx
    with ctx.engine(write=False) as engine:
        yield engine
