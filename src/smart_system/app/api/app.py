"""Application factory: wires core HTTP with application routes and assets."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI

from ...core.auth.routes import router as auth_router
from ...core.http.app import create_app as create_core_app
from ..service.container import AppContext, build_context, load_settings
from .routes import admin, agent, assignments, corrections, courses, documents, faqs, lecture, management, platform_ops, qa, quiz, teaching

CORE_WEB_DIR = Path(__file__).resolve().parents[2] / "core" / "web"
SMART_SYSTEM_WEB_DIR = Path(__file__).resolve().parents[1] / "web"


def create_app(settings=None, context: AppContext | None = None) -> FastAPI:
    context = context or build_context(settings or load_settings())
    return create_core_app(
        context.settings,
        context,
        routers=(
            auth_router,
            courses.router,
            management.router,
            documents.router,
            qa.router,
            corrections.router,
            faqs.router,
            platform_ops.router,
            agent.router,
            admin.router,
            teaching.router,
            quiz.router,
            assignments.router,
            lecture.router,
        ),
        static_mounts=(
            ("/static/core", CORE_WEB_DIR),
            ("/static/app", SMART_SYSTEM_WEB_DIR),
        ),
        index_file=SMART_SYSTEM_WEB_DIR / "spa" / "index.html",
        title="smart_system",
        description="Course knowledge system: catalog, documents and grounded question answering.",
    )
