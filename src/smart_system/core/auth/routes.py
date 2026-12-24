"""HTTP routes for login, logout, current account and password change."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ..http.deps import client_ip, get_context, get_session
from ..http.responses import success
from ..runtime.container import AppContext
from .models import AuthSession

router = APIRouter(prefix="/auth", tags=["auth"])


class LoginIn(BaseModel):
    account: str = Field(min_length=1, max_length=64)
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordIn(BaseModel):
    old_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=8, max_length=128)


def _set_auth_cookies(response: JSONResponse, ctx: AppContext, token: str, csrf: str) -> None:
    max_age = ctx.settings.session_absolute_hours * 3600
    response.set_cookie(
        ctx.settings.cookie_name,
        token,
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=ctx.settings.cookie_secure,
        path="/",
    )
    response.set_cookie(
        ctx.settings.csrf_cookie_name,
        csrf,
        max_age=max_age,
        httponly=False,
        samesite="lax",
        secure=ctx.settings.cookie_secure,
        path="/",
    )


def _user_payload(ctx: AppContext, account) -> dict:
    """Kernel account fields plus the resolved business profile (role, display name)."""
    actor = ctx.resolve_actor(account)
    return {**account.as_dict(), "role": actor.role, "display_name": actor.display_name}


def _clear_auth_cookies(response: JSONResponse, ctx: AppContext) -> None:
    response.delete_cookie(ctx.settings.cookie_name, path="/")
    response.delete_cookie(ctx.settings.csrf_cookie_name, path="/")


@router.post("/login", summary="Log in")
def login(
    payload: LoginIn,
    request: Request,
    ctx: AppContext = Depends(get_context),
) -> JSONResponse:
    token, csrf, account = ctx.auth.login(
        payload.account,
        payload.password,
        ip=client_ip(request),
        user_agent=request.headers.get("User-Agent", ""),
    )
    response = success(
        {
            "user": _user_payload(ctx, account),
            "csrf_token": csrf,
            "expires_in": ctx.settings.session_absolute_hours * 3600,
        },
        "Logged in",
    )
    _set_auth_cookies(response, ctx, token, csrf)
    return response


@router.post("/logout", summary="Log out")
def logout(request: Request, ctx: AppContext = Depends(get_context)) -> JSONResponse:
    ctx.auth.logout(request.cookies.get(ctx.settings.cookie_name))
    response = success(None, "Logged out")
    _clear_auth_cookies(response, ctx)
    return response


@router.get("/me", summary="Current account")
def me(
    session: AuthSession = Depends(get_session),
    ctx: AppContext = Depends(get_context),
) -> JSONResponse:
    return success(
        {
            "user": _user_payload(ctx, session.account),
            "csrf_token": session.csrf_token,
            "expires_at": session.expires_at.strftime("%Y-%m-%d %H:%M:%S"),
        }
    )


@router.post("/change-password", summary="Change password")
def change_password(
    payload: ChangePasswordIn,
    session: AuthSession = Depends(get_session),
    ctx: AppContext = Depends(get_context),
) -> JSONResponse:
    ctx.auth.change_password(session.account.id, payload.old_password, payload.new_password)
    response = success(None, "Password changed; log in again with the new password")
    _clear_auth_cookies(response, ctx)
    return response
