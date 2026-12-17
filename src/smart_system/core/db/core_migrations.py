"""Kernel-owned tables: accounts, sessions, audit, parameters, secrets."""

from __future__ import annotations

from .migrate import Migration

from ..audit import audit_table_statements

_CORE_V1 = (
    """
    CREATE TABLE core_accounts (
        id TEXT PRIMARY KEY,
        password_hash TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('active','disabled')),
        must_change_password INTEGER NOT NULL DEFAULT 0 CHECK (must_change_password IN (0,1)),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE core_sessions (
        token_hash TEXT PRIMARY KEY,
        account_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        created_at TEXT NOT NULL,
        expires_at TEXT NOT NULL,
        last_seen_at TEXT NOT NULL,
        ip TEXT NOT NULL DEFAULT '',
        user_agent TEXT NOT NULL DEFAULT '',
        csrf_token TEXT NOT NULL
    )
    """,
    "CREATE INDEX ix_core_sessions_account ON core_sessions(account_id)",
    "CREATE INDEX ix_core_sessions_expiry ON core_sessions(expires_at)",
    *audit_table_statements("audit_logs"),
    """
    CREATE TABLE system_params (
        code TEXT PRIMARY KEY,
        value TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        updated_by TEXT
    )
    """,
    """
    CREATE TABLE app_secrets (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
)

CORE_MIGRATIONS: tuple[Migration, ...] = (
    Migration("core", 1, "core_accounts_sessions_audit_params", _CORE_V1),
)
