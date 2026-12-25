"""Regression tests for lightweight hardening fixes (app v11)."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from smart_system.app.config import AppSettings
from smart_system.app.integrations.url_guard import validate_model_url
from smart_system.core.errors import ConfigError, ValidationFailed
from tests.conftest import ROOT
from tests.helpers import PASSWORD


def test_production_requires_strong_secret_key(monkeypatch, tmp_path, capsys):
    monkeypatch.delenv("SMART_SYSTEM_SECRET_KEY", raising=False)
    monkeypatch.setenv("SMART_SYSTEM_ENV", "production")
    monkeypatch.setenv("SMART_SYSTEM_COOKIE_SECURE", "true")
    with pytest.raises(ConfigError, match="SMART_SYSTEM_SECRET_KEY"):
        AppSettings.from_env(project_root=tmp_path, env_file=tmp_path / "missing.env")

    monkeypatch.setenv("SMART_SYSTEM_SECRET_KEY", "change-me-to-a-long-random-string")
    with pytest.raises(ConfigError, match="SMART_SYSTEM_SECRET_KEY"):
        AppSettings.from_env(project_root=tmp_path, env_file=tmp_path / "missing.env")

    monkeypatch.delenv("SMART_SYSTEM_SECRET_KEY", raising=False)
    monkeypatch.setenv("SMART_SYSTEM_ENV", "test")
    settings = AppSettings.from_env(project_root=tmp_path, env_file=tmp_path / "missing.env")
    assert len(settings.secret_key) >= 32
    assert "ephemeral" in capsys.readouterr().err


@pytest.mark.parametrize(
    "url",
    [
        "ftp://api.example.com/v1",
        "https://user:secret@api.example.com/v1",
        "http://127.0.0.1:11434/v1",
        "http://localhost:11434/v1",
        "http://169.254.169.254/latest/meta-data",
        "http://[fe80::1]/v1",
        "http://10.0.0.5/v1",
        "http://192.168.1.10/v1",
        "http://172.16.0.1/v1",
        "http://[fc00::1]/v1",
        "http://[::ffff:127.0.0.1]/v1",
    ],
)
def test_model_url_blocks_ssrf_targets_by_default(monkeypatch, url):
    monkeypatch.delenv("SMART_SYSTEM_ALLOW_LOCAL_MODEL_URL", raising=False)
    with pytest.raises(ValidationFailed):
        validate_model_url(url)


def test_model_url_local_switch_allows_ollama_but_never_metadata(monkeypatch):
    monkeypatch.setenv("SMART_SYSTEM_ALLOW_LOCAL_MODEL_URL", "true")
    assert validate_model_url("http://127.0.0.1:11434/v1") == "http://127.0.0.1:11434/v1"
    assert validate_model_url("http://localhost:11434/v1?key=leak") == "http://localhost:11434/v1"
    for url in ("http://169.254.169.254/latest/meta-data", "http://[fe80::1]/v1"):
        with pytest.raises(ValidationFailed):
            validate_model_url(url)


def test_provider_create_rejects_local_url_by_default(client, ctx, admin, monkeypatch):
    monkeypatch.delenv("SMART_SYSTEM_ALLOW_LOCAL_MODEL_URL", raising=False)
    from tests.helpers import login

    headers = login(client, "admin1")
    denied = client.post(
        "/api/settings/providers",
        headers=headers,
        json={
            "name": "本地模型",
            "kind": "chat",
            "base_url": "http://127.0.0.1:11434/v1",
            "model": "qwen",
        },
    )
    assert denied.status_code == 422, denied.text

    monkeypatch.setenv("SMART_SYSTEM_ALLOW_LOCAL_MODEL_URL", "true")
    allowed = client.post(
        "/api/settings/providers",
        headers=headers,
        json={
            "name": "本地模型",
            "kind": "chat",
            "base_url": "http://127.0.0.1:11434/v1",
            "model": "qwen",
        },
    )
    assert allowed.status_code == 201, allowed.text


def test_init_admin_runs_after_demo_accounts_exist(ctx, settings):
    ctx.create_account("demo-student", PASSWORD, role="student", display_name="Demo Student")
    result = ctx.bootstrap_admin()
    assert result.created is True
    assert result.account_id == settings.initial_admin_id
    again = ctx.bootstrap_admin()
    assert again.created is False
    assert "administrator already exists" in again.message


def test_no_duplicate_test_names_in_suite():
    seen: dict[str, Path] = {}
    for path in sorted((ROOT / "tests").glob("test_*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        names = []
        for node in tree.body:
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name.startswith("test_"):
                names.append(node.name)
            if isinstance(node, ast.ClassDef):
                for sub in node.body:
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)) and sub.name.startswith("test_"):
                        names.append(sub.name)
        for name in names:
            key = f"{path.name}::{name}"
            assert key not in seen, f"Duplicate test definition: {key}"
            seen[key] = path
