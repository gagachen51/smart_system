from __future__ import annotations

import json
import sqlite3

import pytest

from smart_system.app.storage.migrations import MIGRATIONS
from smart_system.core.audit import AuditWriter
from smart_system.core.db.database import Database
from smart_system.core.errors import ValidationFailed
from smart_system.core.types import Result
from tests.helpers import NOW


def test_migrations_are_composite_and_idempotent(tmp_path):
    db = Database(tmp_path / "migrations.db")
    first = db.migrate(MIGRATIONS)
    assert ("core", 1) in first
    assert ("app", 1) in first
    assert ("app", 2) in first
    assert ("app", 3) in first
    assert ("app", 4) in first
    assert ("app", 5) in first
    assert ("app", 6) in first
    assert ("app", 9) in first
    assert ("app", 10) in first
    assert ("app", 11) in first
    assert db.schema_versions() == {"core": 1, "app": 11}

    second = db.migrate(MIGRATIONS)
    assert second == []
    assert db.schema_versions() == {"core": 1, "app": 11}


def test_audit_writer_redacts_nested_sensitive_fields(ctx):
    with ctx.db.transaction() as conn:
        writer = AuditWriter(conn)
        writer.write(
            actor_id="actor-1",
            actor_role="admin",
            action="test.event",
            target_type="course",
            target_id="CS101",
            details={
                "visible": "ok",
                "password": "plain-secret",
                "nested": {"access_token": "token-secret", "list": [{"credential": "cred-secret"}]},
            },
            now=NOW,
        )
    with ctx.db.read() as conn:
        row = conn.execute(
            "SELECT details_json FROM audit_logs WHERE action = 'test.event'"
        ).fetchone()
        details = json.loads(row["details_json"])
    assert details["visible"] == "ok"
    assert details["password"] == "[REDACTED]"
    assert details["nested"]["access_token"] == "[REDACTED]"
    assert details["nested"]["list"][0]["credential"] == "[REDACTED]"
    assert "plain-secret" not in row["details_json"]


def test_audit_table_blocks_update_and_delete(ctx):
    with ctx.db.transaction() as conn:
        AuditWriter(conn).write(
            actor_id="SYSTEM",
            actor_role="system",
            action="test.event",
            target_type="course",
            target_id="CS101",
            now=NOW,
        )
    with pytest.raises(sqlite3.DatabaseError):
        with ctx.db.transaction() as conn:
            conn.execute("UPDATE audit_logs SET action = 'tampered'")
    with pytest.raises(sqlite3.DatabaseError):
        with ctx.db.transaction() as conn:
            conn.execute("DELETE FROM audit_logs")
    with ctx.db.read() as conn:
        count = conn.execute("SELECT COUNT(*) AS c FROM audit_logs").fetchone()["c"]
    assert count == 1


def test_result_failure_keeps_side_effects_while_app_error_rolls_back(ctx):
    def reject(error: bool):
        with ctx.db.transaction() as conn:
            AuditWriter(conn).write(
                actor_id="SYSTEM", actor_role="system", action="test.rejected",
                target_type="course", target_id="CS101", now=NOW,
            )
            if error:
                raise ValidationFailed("Invalid course")
            return Result.failure("Rejected", code="REJECTED")

    assert reject(error=False).code == "REJECTED"
    with pytest.raises(ValidationFailed):
        reject(error=True)
    with ctx.db.read() as conn:
        rows = conn.execute(
            "SELECT COUNT(*) AS c FROM audit_logs WHERE action = 'test.rejected'"
        ).fetchone()["c"]
    assert rows == 1
