"""FastAPI application factory with generic middleware and error handling."""

from __future__ import annotations

import sqlite3
import time
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Sequence

from fastapi import APIRouter, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.middleware.base import BaseHTTPMiddleware

from ... import __version__
from ..config import BaseSettings
from ..errors import AppError
from ..logging_setup import configure_logging, get_logger, request_id_var
from ..runtime.container import AppContext
from ..security import constant_time_equals

logger = get_logger("app.http")

_MUTATING = {"POST", "PUT", "PATCH", "DELETE"}
_CSRF_EXEMPT = {"/api/auth/login", "/api/auth/register"}


class RequestMiddleware(BaseHTTPMiddleware):
    """Request id, CSRF double-submit check, security headers and access log."""

    def __init__(self, app, settings: BaseSettings) -> None:  # type: ignore[no-untyped-def]
        super().__init__(app)
        self.settings = settings

    async def dispatch(self, request: Request, call_next):  # type: ignore[no-untyped-def]
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        try:
            if self._csrf_failed(request):
                return JSONResponse(
                    {
                        "ok": False,
                        "error": {
                            "code": "CSRF_FAILED",
                            "message": "Request verification failed; refresh and try again",
                            "rule": "",
                            "details": {},
                        },
                    },
                    status_code=403,
                )
            response = await call_next(request)
        finally:
            request_id_var.reset(token)

        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
            "script-src 'self'; connect-src 'self'; base-uri 'none'; form-action 'self'"
        )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"

        if not request.url.path.startswith("/static/"):
            logger.info(
                "%s %s %s %sms",
                request.method,
                request.url.path,
                response.status_code,
                elapsed_ms,
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status": response.status_code,
                    "duration_ms": elapsed_ms,
                },
            )
        return response

    def _csrf_failed(self, request: Request) -> bool:
        if request.method not in _MUTATING:
            return False
        path = request.url.path
        if not path.startswith("/api/") or path in _CSRF_EXEMPT:
            return False
        cookie = request.cookies.get(self.settings.csrf_cookie_name)
        header = request.headers.get("X-CSRF-Token")
        return not constant_time_equals(cookie, header)


def create_app(
    settings: BaseSettings,
    context: AppContext,
    *,
    routers: Sequence[APIRouter],
    static_mounts: Sequence[tuple[str, Path]] = (),
    index_file: Path | None = None,
    title: str = "Application",
    description: str = "",
) -> FastAPI:
    """Build an application around an initialized runtime context.

    The kernel knows nothing about business routes; the application passes its
    routers and static directories here.
    """

    settings.validate()
    configure_logging(settings.log_level, settings.log_json)

    @asynccontextmanager
    async def lifespan(app: FastAPI):  # type: ignore[no-untyped-def]
        context.initialize()
        if not settings.is_test:
            context.bootstrap_admin()
        context.start_background_jobs()
        logger.info("service started %s", settings.public_summary())
        try:
            yield
        finally:
            context.stop_background_jobs()
            logger.info("service stopped")

    app = FastAPI(
        title=title,
        version=__version__,
        description=description,
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
        lifespan=lifespan,
    )
    app.state.ctx = context
    app.state.settings = settings
    app.add_middleware(RequestMiddleware, settings=settings)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=list(settings.cors_origins),
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=[
            "Authorization",
            "X-CSRF-Token",
            "Content-Type",
            "Accept",
            "X-Request-ID",
        ],
        expose_headers=["X-Request-ID"],
        max_age=600,
    )

    @app.exception_handler(AppError)
    async def handle_app_error(request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(exc.to_payload(), status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def handle_validation(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {
                "field": ".".join(str(part) for part in item["loc"][1:]),
                "message": item["msg"],
            }
            for item in exc.errors()
        ]
        return JSONResponse(
            {
                "ok": False,
                "error": {
                    "code": "VALIDATION_ERROR",
                    "message": "Submitted data is invalid",
                    "rule": "",
                    "details": details,
                },
            },
            status_code=422,
        )

    @app.exception_handler(sqlite3.OperationalError)
    async def handle_storage(request: Request, exc: sqlite3.OperationalError) -> JSONResponse:
        logger.error("storage unavailable path=%s: %s", request.url.path, exc)
        return JSONResponse(
            {
                "ok": False,
                "error": {
                    "code": "STORAGE_UNAVAILABLE",
                    "message": "Storage is temporarily unavailable",
                    "rule": "",
                    "details": {"request_id": request_id_var.get()},
                },
            },
            status_code=503,
        )

    @app.exception_handler(Exception)
    async def handle_unexpected(request: Request, exc: Exception) -> JSONResponse:
        logger.exception("unhandled error path=%s", request.url.path)
        return JSONResponse(
            {
                "ok": False,
                "error": {
                    "code": "INTERNAL_ERROR",
                    "message": "The server could not complete the request",
                    "rule": "",
                    "details": {"request_id": request_id_var.get()},
                },
            },
            status_code=500,
        )

    for router in routers:
        app.include_router(router, prefix="/api")

    for prefix, directory in static_mounts:
        if Path(directory).is_dir():
            name = "static-" + prefix.strip("/").replace("/", "-")
            app.mount(prefix, StaticFiles(directory=str(directory)), name=name)

    if index_file is not None and Path(index_file).is_file():

        @app.get("/", include_in_schema=False)
        async def index() -> FileResponse:
            return FileResponse(index_file)

    return app
