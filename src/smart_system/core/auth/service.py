"""Authentication, session management and login rate limiting.

No web-framework imports live here; cookies and HTTP concerns are in
``core.auth.routes``.
"""

from __future__ import annotations

import os
import sqlite3
import threading
import unicodedata
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Callable

from ..config import BaseSettings
from ..db.database import Database
from ..errors import Conflict, Forbidden, RateLimited, RuleViolation, Unauthenticated, ValidationFailed
from ..security import (
    generate_initial_password,
    hash_password,
    hash_token,
    new_csrf_token,
    new_session_token,
    password_policy_error,
    verify_password,
)
from ..types import Clock
from .models import Account, AuthSession

FMT = "%Y-%m-%d %H:%M:%S"


def normalize_account_id(value: str) -> str:
    return unicodedata.normalize("NFKC", value or "").strip().casefold()


def _fmt(value: datetime) -> str:
    return value.strftime(FMT)


def _parse(value: str | None) -> datetime | None:
    return datetime.strptime(value, FMT) if value else None


def _account_from_row(row: sqlite3.Row) -> Account:
    return Account(
        id=row["id"],
        password_hash=row["password_hash"],
        status=row["status"],
        must_change_password=bool(row["must_change_password"]),
        created_at=_parse(row["created_at"]),
        updated_at=_parse(row["updated_at"]),
    )


def create_account(
    conn: sqlite3.Connection,
    account_id: str,
    password: str,
    *,
    must_change_password: bool = False,
    now: datetime | None = None,
) -> Account:
    """Insert an account inside the caller's transaction (no commit)."""

    normalised = normalize_account_id(account_id)
    if not normalised:
        raise ValidationFailed("Account id must not be empty")
    policy_error = password_policy_error(password)
    if policy_error:
        raise ValidationFailed(policy_error, code="WEAK_PASSWORD")
    timestamp = now or datetime.now()
    try:
        conn.execute(
            """
            INSERT INTO core_accounts(
                id, password_hash, status, must_change_password, created_at, updated_at
            ) VALUES (?, ?, 'active', ?, ?, ?)
            """,
            (
                normalised,
                hash_password(password),
                1 if must_change_password else 0,
                _fmt(timestamp),
                _fmt(timestamp),
            ),
        )
    except sqlite3.IntegrityError as exc:
        raise Conflict(f"Account already exists: {normalised}") from exc
    return Account(
        id=normalised,
        password_hash="",
        status="active",
        must_change_password=must_change_password,
        created_at=timestamp,
        updated_at=timestamp,
    )


def get_account(conn: sqlite3.Connection, account_id: str) -> Account | None:
    row = conn.execute(
        "SELECT * FROM core_accounts WHERE id = ?", (normalize_account_id(account_id),)
    ).fetchone()
    return _account_from_row(row) if row else None


class LoginRateLimiter:
    """In-process sliding-window limiter with bounded key storage."""

    def __init__(
        self,
        max_attempts: int = 5,
        window_seconds: int = 300,
        lock_seconds: int = 300,
        *,
        max_keys: int = 10_000,
        sweep_every: int = 256,
    ) -> None:
        if max_attempts < 1 or max_keys < 1:
            raise ValueError("max_attempts / max_keys must be positive")
        self.max_attempts = max_attempts
        self.window = timedelta(seconds=window_seconds)
        self.lock = timedelta(seconds=lock_seconds)
        self.max_keys = max_keys
        self.sweep_every = max(1, sweep_every)
        self._failures: dict[str, list[datetime]] = {}
        self._locked_until: dict[str, datetime] = {}
        self._mutex = threading.Lock()
        self._ops = 0

    def size(self) -> int:
        with self._mutex:
            return self._size_locked()

    def check(self, key: str, now: datetime) -> None:
        with self._mutex:
            self._tick(now)
            locked = self._locked_until.get(key)
            if locked is None:
                return
            if now < locked:
                minutes = int((locked - now).total_seconds() // 60) + 1
                raise RateLimited(f"Too many attempts; retry in {minutes} minutes")
            self._drop_locked(key)

    def fail(self, key: str, now: datetime) -> None:
        with self._mutex:
            self._tick(now)
            if key not in self._failures and key not in self._locked_until:
                if self._size_locked() >= self.max_keys:
                    self._sweep_locked(now)
                    if self._size_locked() >= self.max_keys:
                        raise RateLimited("Too many login attempts; try again later")
            attempts = [t for t in self._failures.get(key, ()) if now - t < self.window]
            attempts.append(now)
            if len(attempts) > self.max_attempts:
                attempts = attempts[-self.max_attempts :]
            self._failures[key] = attempts
            if len(attempts) >= self.max_attempts:
                self._locked_until[key] = now + self.lock

    def reset(self, key: str) -> None:
        with self._mutex:
            self._failures.pop(key, None)
            self._locked_until.pop(key, None)

    def sweep(self, now: datetime) -> None:
        with self._mutex:
            self._sweep_locked(now)

    def _tick(self, now: datetime) -> None:
        self._ops += 1
        if self._ops % self.sweep_every == 0:
            self._sweep_locked(now)

    def _sweep_locked(self, now: datetime) -> None:
        for key in [key for key, until in self._locked_until.items() if now >= until]:
            del self._locked_until[key]
            self._failures.pop(key, None)
        for key, attempts in list(self._failures.items()):
            if key in self._locked_until:
                continue
            fresh = [t for t in attempts if now - t < self.window]
            if fresh:
                self._failures[key] = fresh
            else:
                del self._failures[key]

    def _drop_locked(self, key: str) -> None:
        self._locked_until.pop(key, None)
        self._failures.pop(key, None)

    def _size_locked(self) -> int:
        return len(self._failures.keys() | self._locked_until.keys())


_DUMMY_PASSWORD_HASH = hash_password(generate_initial_password(16))


@dataclass(frozen=True, slots=True)
class BootstrapResult:
    created: bool
    account_id: str | None
    password: str | None
    credentials_path: Path
    message: str


class AuthService:
    def __init__(self, db: Database, settings: BaseSettings) -> None:
        self.db = db
        self.settings = settings
        self.limiter = LoginRateLimiter()

    def login(
        self,
        account_id: str,
        password: str,
        *,
        ip: str = "",
        user_agent: str = "",
        now: datetime | None = None,
    ) -> tuple[str, str, Account]:
        now = now or datetime.now()
        normalised = normalize_account_id(account_id)
        key = f"{ip}|{normalised}"
        self.limiter.check(key, now)

        with self.db.transaction(write=False) as conn:
            account = get_account(conn, normalised)
            stored_hash = account.password_hash if account is not None else _DUMMY_PASSWORD_HASH
            active_at_read = bool(account and account.is_active)

        password_ok = verify_password(password, stored_hash)
        if account is None or not password_ok:
            self.limiter.fail(key, now)
            raise Unauthenticated("Incorrect account or password")
        if not active_at_read:
            raise Forbidden("Account is disabled")

        with self.db.transaction() as conn:
            fresh = get_account(conn, normalised)
            if fresh is None or not fresh.is_active:
                raise Forbidden("Account is disabled")
            token = new_session_token()
            csrf = new_csrf_token()
            expires_at = now + timedelta(hours=self.settings.session_absolute_hours)
            conn.execute(
                """
                INSERT INTO core_sessions(
                    token_hash, account_id, created_at, expires_at,
                    last_seen_at, ip, user_agent, csrf_token
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    hash_token(token),
                    fresh.id,
                    _fmt(now),
                    _fmt(expires_at),
                    _fmt(now),
                    ip,
                    user_agent[:300],
                    csrf,
                ),
            )
            conn.execute(
                """
                DELETE FROM core_sessions
                WHERE account_id = ? AND token_hash NOT IN (
                    SELECT token_hash FROM core_sessions
                    WHERE account_id = ? ORDER BY created_at DESC, token_hash DESC LIMIT 5
                )
                """,
                (fresh.id, fresh.id),
            )
            self.limiter.reset(key)
            return token, csrf, fresh

    def authenticate(self, token: str | None, *, now: datetime | None = None) -> AuthSession | None:
        if not token:
            return None
        now = now or datetime.now()
        digest = hash_token(token)
        with self.db.read() as conn:
            row = conn.execute(
                """
                SELECT s.token_hash, s.created_at, s.expires_at, s.last_seen_at, s.csrf_token,
                       a.id, a.password_hash, a.status, a.must_change_password,
                       a.created_at AS account_created_at, a.updated_at AS account_updated_at
                FROM core_sessions s
                JOIN core_accounts a ON a.id = s.account_id
                WHERE s.token_hash = ?
                """,
                (digest,),
            ).fetchone()
        if row is None:
            return None
        expires_at = _parse(row["expires_at"])
        last_seen_at = _parse(row["last_seen_at"])
        if expires_at is None or last_seen_at is None:
            return None
        if now >= expires_at:
            return None
        if now - last_seen_at > timedelta(minutes=self.settings.session_idle_minutes):
            return None
        account = Account(
            id=row["id"],
            password_hash=row["password_hash"],
            status=row["status"],
            must_change_password=bool(row["must_change_password"]),
            created_at=_parse(row["account_created_at"]),
            updated_at=_parse(row["account_updated_at"]),
        )
        if not account.is_active:
            return None
        if (now - last_seen_at).total_seconds() > 60:
            try:
                with self.db.transaction() as conn:
                    conn.execute(
                        "UPDATE core_sessions SET last_seen_at = ? WHERE token_hash = ?",
                        (_fmt(now), digest),
                    )
            except sqlite3.Error:
                pass
        return AuthSession(
            account=account,
            token_hash=digest,
            csrf_token=row["csrf_token"],
            expires_at=expires_at,
            last_seen_at=last_seen_at,
        )

    def logout(self, token: str | None) -> None:
        if not token:
            return
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM core_sessions WHERE token_hash = ?", (hash_token(token),))

    def change_password(
        self,
        account_id: str,
        old_password: str,
        new_password: str,
        *,
        now: datetime | None = None,
    ) -> None:
        now = now or datetime.now()
        normalised = normalize_account_id(account_id)
        with self.db.read() as conn:
            account = get_account(conn, normalised)
        if account is None:
            raise Unauthenticated("Account no longer exists")
        if not verify_password(old_password, account.password_hash):
            raise RuleViolation("Current password is incorrect", code="INVALID_PASSWORD")
        policy_error = password_policy_error(new_password)
        if policy_error:
            raise ValidationFailed(policy_error, code="WEAK_PASSWORD")
        if verify_password(new_password, account.password_hash):
            raise RuleViolation("New password must differ from the current password", code="PASSWORD_REUSED")
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE core_accounts
                SET password_hash = ?, must_change_password = 0, updated_at = ?
                WHERE id = ?
                """,
                (hash_password(new_password), _fmt(now), normalised),
            )
            conn.execute("DELETE FROM core_sessions WHERE account_id = ?", (normalised,))

    def reset_password(
        self,
        account_id: str,
        *,
        new_password: str | None = None,
        now: datetime | None = None,
    ) -> str:
        now = now or datetime.now()
        normalised = normalize_account_id(account_id)
        with self.db.read() as conn:
            account = get_account(conn, normalised)
        if account is None:
            raise Unauthenticated("Account no longer exists")
        initial = new_password or generate_initial_password(20)
        policy_error = password_policy_error(initial)
        if policy_error:
            raise ValidationFailed(policy_error, code="WEAK_PASSWORD")
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE core_accounts
                SET password_hash = ?, must_change_password = 1, updated_at = ?
                WHERE id = ?
                """,
                (hash_password(initial), _fmt(now), normalised),
            )
            conn.execute("DELETE FROM core_sessions WHERE account_id = ?", (normalised,))
        return initial

    def purge_expired(self, now: datetime | None = None) -> int:
        now = now or datetime.now()
        with self.db.transaction() as conn:
            cursor = conn.execute("DELETE FROM core_sessions WHERE expires_at <= ?", (_fmt(now),))
            return int(cursor.rowcount or 0)


def write_credentials_file(path: Path, *, account_id: str, password: str, created_at: datetime) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    content = (
        "One-time initial administrator credentials\n"
        f"account={account_id}\n"
        f"password={password}\n"
        f"created_at={created_at.strftime(FMT)}\n"
        "Change this password immediately after the first login. Do not commit this file.\n"
    )
    path.write_text(content, encoding="utf-8")
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass


def bootstrap_admin_account(
    db: Database,
    settings: BaseSettings,
    *,
    account_id: str | None = None,
    password: str | None = None,
    now: datetime | None = None,
    clock: Clock | None = None,
    on_created: Callable[[sqlite3.Connection, Account], None] | None = None,
) -> BootstrapResult:
    """Create the first administrator only when no administrator exists.

    The generated credential is written to a one-time file that is ignored by
    version control.  Re-running this function never resets an existing
    administrator.
    """

    timestamp = now or (clock.now() if clock else datetime.now())
    credentials_path = settings.resolve_credentials_path()
    with db.read() as conn:
        existing = int(
            conn.execute("SELECT COUNT(*) AS c FROM account_profiles WHERE role = 'admin'").fetchone()["c"]
        )
    if existing > 0:
        return BootstrapResult(
            created=False,
            account_id=None,
            password=None,
            credentials_path=credentials_path,
            message="An administrator already exists; initial administrator was not recreated",
        )

    target = normalize_account_id(account_id or settings.initial_admin_id)
    if not target:
        raise ValidationFailed("Administrator account id must not be empty")
    initial = password or generate_initial_password(20)
    policy_error = password_policy_error(initial)
    if policy_error:
        raise ValidationFailed(policy_error, code="WEAK_PASSWORD")

    with db.transaction() as conn:
        account = create_account(
            conn,
            target,
            initial,
            must_change_password=True,
            now=timestamp,
        )
        if on_created is not None:
            on_created(conn, account)

    write_credentials_file(
        credentials_path,
        account_id=target,
        password=initial,
        created_at=timestamp,
    )
    return BootstrapResult(
        created=True,
        account_id=target,
        password=initial,
        credentials_path=credentials_path,
        message="Initial administrator created; change the password after first login",
    )
