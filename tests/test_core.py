from __future__ import annotations

from pathlib import Path

import pytest

from smart_system.app.config import AppSettings
from smart_system.core.audit import redact_sensitive
from smart_system.core.config import BaseSettings
from smart_system.core.errors import ConfigError, ExportLimitExceeded
from smart_system.core.params import ConsistencyRule, ParamSet, ParamSpec
from smart_system.core.reporting.csv_export import build_csv_text, csv_safe
from smart_system.core.security import generate_initial_password, password_policy_error
from smart_system.core.types import Page, Result


def test_production_rejects_insecure_settings():
    with pytest.raises(ConfigError):
        BaseSettings(env="production", cookie_secure=False).validate()
    with pytest.raises(ConfigError):
        BaseSettings(env="production", cookie_secure=True, demo_mode=True).validate()
    BaseSettings(env="production", cookie_secure=True).validate()


def test_relative_paths_resolve_against_project_root(tmp_path):
    settings = BaseSettings(project_root=tmp_path, db_path=Path("var/demo.db"))
    assert settings.resolve_db_path() == (tmp_path / "var" / "demo.db").resolve()
    absolute = tmp_path / "absolute.db"
    assert settings.resolve_path(absolute) == absolute.resolve()


def test_env_prefix_is_configurable_without_touching_other_names(monkeypatch, tmp_path):
    monkeypatch.setenv("DEMO_ENV", "test")
    monkeypatch.setenv("DEMO_DB_PATH", "var/demo.db")
    settings = AppSettings.from_env(
        prefix="DEMO",
        project_root=tmp_path,
        env_file=tmp_path / "missing.env",
    )
    assert settings.env == "test"
    assert settings.resolve_db_path() == (tmp_path / "var" / "demo.db").resolve()


def test_result_and_page_contract():
    success = Result.success({"id": 1}, "done")
    failure = Result.failure("blocked", code="INVALID", rule="PR-01", data={"from": "a"})
    assert success.ok and success.status_code == 200
    assert not failure.ok and failure.status_code == 409
    assert Page(items=[], total=0).as_dict() == {
        "items": [],
        "total": 0,
        "page": 1,
        "page_size": 20,
    }


def test_param_validation_and_consistency():
    custom = ParamSet(
        (
            ParamSpec("a", "A", "int", "1", 0, 10),
            ParamSpec("b", "B", "int", "5", 0, 10),
        )
    )
    rule = ConsistencyRule("order", "a must be <= b", lambda p: p.int("a") <= p.int("b"))
    assert custom.check_consistency([rule]) == []
    assert custom.overridden(a=7).check_consistency([rule]) == ["a must be <= b"]
    with pytest.raises(ValueError):
        custom.overridden(a=11)


def test_csv_formula_protection_and_row_limit():
    assert csv_safe("=SUM(1,1)") == "'=SUM(1,1)"
    assert csv_safe("+cmd") == "'+cmd"
    assert csv_safe(" @value") == "' @value"
    assert csv_safe("normal") == "normal"
    text = build_csv_text(["title"], [["=SUM(1,1)"], ["safe"]])
    assert text.startswith("\ufeff")
    assert "'=SUM(1,1)" in text
    with pytest.raises(ExportLimitExceeded):
        build_csv_text(["a"], [["x"], ["y"]], max_rows=1)


def test_generated_passwords_always_satisfy_policy():
    for _ in range(100):
        password = generate_initial_password()
        assert len(password) >= 12
        assert password_policy_error(password) is None


def test_audit_redaction_is_recursive_and_case_insensitive():
    payload = {
        "account": "alice",
        "Password": "secret-password",
        "nested": {"access_token": "abc", "items": [{"credential": "xyz", "ok": 1}]},
    }
    cleaned = redact_sensitive(payload)
    assert cleaned["account"] == "alice"
    assert cleaned["Password"] == "[REDACTED]"
    assert cleaned["nested"]["access_token"] == "[REDACTED]"
    assert cleaned["nested"]["items"][0]["credential"] == "[REDACTED]"
    assert cleaned["nested"]["items"][0]["ok"] == 1
