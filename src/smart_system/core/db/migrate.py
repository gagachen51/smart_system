"""Namespaced, idempotent schema migrations.

``schema_migrations`` uses ``(component, version)`` as its primary key, so the
kernel and every application can version independently without collisions.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass
from typing import Sequence


@dataclass(frozen=True, slots=True)
class Migration:
    component: str
    version: int
    name: str
    statements: tuple[str, ...]


def validate_migrations(migrations: Sequence[Migration]) -> None:
    seen: set[tuple[str, int]] = set()
    last_by_component: dict[str, int] = {}
    for migration in migrations:
        if not migration.component.strip():
            raise ValueError("Migration component must not be empty")
        if migration.version <= 0:
            raise ValueError("Migration version must be positive")
        key = (migration.component, migration.version)
        if key in seen:
            raise ValueError(f"Duplicate migration: {key}")
        seen.add(key)
        previous = last_by_component.get(migration.component)
        if previous is not None and migration.version <= previous:
            raise ValueError(
                f"Migration versions for {migration.component!r} must be increasing"
            )
        last_by_component[migration.component] = migration.version


def ensure_schema_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS schema_migrations (
            component TEXT NOT NULL,
            version INTEGER NOT NULL,
            name TEXT NOT NULL,
            applied_at TEXT NOT NULL DEFAULT (datetime('now','localtime')),
            PRIMARY KEY (component, version)
        )
        """
    )


def applied_migrations(conn: sqlite3.Connection) -> set[tuple[str, int]]:
    ensure_schema_table(conn)
    rows = conn.execute("SELECT component, version FROM schema_migrations").fetchall()
    return {(str(row["component"]), int(row["version"])) for row in rows}


def apply_migrations(conn: sqlite3.Connection, migrations: Sequence[Migration]) -> list[tuple[str, int]]:
    """Apply pending migrations on ``conn``; the caller owns the transaction."""

    validate_migrations(migrations)
    applied = applied_migrations(conn)
    newly_applied: list[tuple[str, int]] = []
    for migration in migrations:
        key = (migration.component, migration.version)
        if key in applied:
            continue
        for statement in migration.statements:
            conn.execute(statement)
        conn.execute(
            "INSERT INTO schema_migrations(component, version, name) VALUES (?, ?, ?)",
            (migration.component, migration.version, migration.name),
        )
        newly_applied.append(key)
    return newly_applied


def schema_versions(conn: sqlite3.Connection) -> dict[str, int]:
    rows = conn.execute(
        "SELECT component, MAX(version) AS version FROM schema_migrations GROUP BY component"
    ).fetchall()
    return {str(row["component"]): int(row["version"]) for row in rows}


def schema_version(conn: sqlite3.Connection, component: str = "app") -> int:
    row = conn.execute(
        "SELECT MAX(version) AS version FROM schema_migrations WHERE component = ?",
        (component,),
    ).fetchone()
    return int(row["version"] or 0) if row else 0
