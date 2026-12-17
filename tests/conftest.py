from __future__ import annotations

import sys
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from smart_system.app.api.app import create_app  # noqa: E402
from smart_system.app.config import AppSettings  # noqa: E402
from smart_system.app.service.container import build_context  # noqa: E402
from tests.helpers import PASSWORD  # noqa: E402


@pytest.fixture
def settings(tmp_path):
    return AppSettings.for_tests(tmp_path / "test.db", project_root=ROOT)


@pytest.fixture
def ctx(settings):
    context = build_context(settings)
    context.initialize()
    return context


@pytest.fixture
def admin(ctx):
    account = ctx.create_account("admin1", PASSWORD, role="admin", display_name="Admin")
    return ctx.resolve_actor(account)


@pytest.fixture
def client(ctx):
    app = create_app(ctx.settings, context=ctx)
    with TestClient(app) as test_client:
        yield test_client
