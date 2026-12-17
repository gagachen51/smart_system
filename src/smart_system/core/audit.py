"""Append-only audit writing, redaction and SQLite protection DDL."""

from __future__ import annotations

import json
import re
import sqlite3
import uuid
from datetime import datetime
from typing import Any, Sequence

from .types import Clock, SystemClock

SENSITIVE_KEY_FRAGMENTS: tuple[str, ...] = (
    "password",
    "token",
    "secret",
    "credential",
    "csrf",
    "authorization",
    "cookie",
)

_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")


def redact_sensitive(value: Any) -> Any:
    """Recursively replace values under sensitive keys with ``[REDACTED]``."""

    if isinstance(value, dict):
        result: dict[str, Any] = {}
        for key, item in value.items():
            text_key = str(key)
            if any(fragment in text_key.lower() for fragment in SENSITIVE_KEY_FRAGMENTS):
                result[text_key] = "[REDACTED]"
            else:
                result[text_key] = redact_sensitive(item)
        return result
    if isinstance(value, (list, tuple)):
        return [redact_sensitive(item) for item in value]
    return value


def audit_trigger_statements(table: str = "audit_logs") -> tuple[str, ...]:
    """Return DDL preventing UPDATE and DELETE on an append-only audit table."""

    if not _IDENTIFIER.match(table):
        raise ValueError(f"Invalid SQL identifier: {table!r}")
    return (
        f"""
        CREATE TRIGGER IF NOT EXISTS trg_{table}_no_update
        BEFORE UPDATE ON {table}
        BEGIN
            SELECT RAISE(ABORT, '{table} is append-only');
        END
        """,
        f"""
        CREATE TRIGGER IF NOT EXISTS trg_{table}_no_delete
        BEFORE DELETE ON {table}
        BEGIN
            SELECT RAISE(ABORT, '{table} is append-only');
        END
        """,
    )


def _json(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


class AuditWriter:
    """Writes audit rows inside the caller's transaction; it never commits."""

    def __init__(self, conn: sqlite3.Connection, *, table: str = "audit_logs") -> None:
        if not _IDENTIFIER.match(table):
            raise ValueError(f"Invalid SQL identifier: {table!r}")
        self.conn = conn
        self.table = table

    def write(
        self,
        *,
        actor_id: str,
        actor_role: str,
        action: str,
        target_type: str,
        target_id: str,
        result: str = "success",
        details: dict[str, Any] | None = None,
        before: dict[str, Any] | None = None,
        after: dict[str, Any] | None = None,
        ip: str = "",
        now: datetime | None = None,
        clock: Clock | None = None,
        event_id: str | None = None,
    ) -> str:
        writer_clock = clock or SystemClock()
        timestamp = now or writer_clock.now()
        identifier = event_id or f"A-{uuid.uuid4().hex[:16]}"
        self.conn.execute(
            f"""
            INSERT INTO {self.table}(
                id, actor_id, actor_role, action, target_type, target_id,
                result, details_json, before_json, after_json, ip, created_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                identifier,
                actor_id,
                actor_role,
                action,
                target_type,
                target_id,
                result,
                _json(redact_sensitive(details) if details is not None else None),
                _json(redact_sensitive(before) if before is not None else None),
                _json(redact_sensitive(after) if after is not None else None),
                ip,
                timestamp.strftime("%Y-%m-%d %H:%M:%S"),
            ),
        )
        return identifier

    def count(self, *, action: str | None = None) -> int:
        if action is None:
            row = self.conn.execute(f"SELECT COUNT(*) AS c FROM {self.table}").fetchone()
        else:
            row = self.conn.execute(
                f"SELECT COUNT(*) AS c FROM {self.table} WHERE action = ?", (action,)
            ).fetchone()
        return int(row[0])

    def list_recent(self, limit: int = 20) -> list[dict[str, Any]]:
        rows = self.conn.execute(
            f"SELECT * FROM {self.table} ORDER BY created_at DESC, id DESC LIMIT ?", (limit,)
        ).fetchall()
        return [dict(row) for row in rows]


def decode_json_field(row: Any, field: str) -> Any:
    raw = row[field]
    return json.loads(raw) if raw else None


def audit_table_statements(table: str = "audit_logs") -> tuple[str, ...]:
    """Return the generic audit table DDL plus append-only triggers."""

    if not _IDENTIFIER.match(table):
        raise ValueError(f"Invalid SQL identifier: {table!r}")
    return (
        f"""
        CREATE TABLE IF NOT EXISTS {table} (
            id TEXT PRIMARY KEY,
            actor_id TEXT NOT NULL,
            actor_role TEXT NOT NULL,
            action TEXT NOT NULL,
            target_type TEXT NOT NULL,
            target_id TEXT NOT NULL,
            result TEXT NOT NULL DEFAULT 'success',
            details_json TEXT,
            before_json TEXT,
            after_json TEXT,
            ip TEXT NOT NULL DEFAULT '',
            created_at TEXT NOT NULL
        )
        """,
        f"CREATE INDEX IF NOT EXISTS ix_{table}_time ON {table}(created_at)",
        f"CREATE INDEX IF NOT EXISTS ix_{table}_actor ON {table}(actor_id)",
        *audit_trigger_statements(table),
    )
