"""SQLite connection, transaction and migration execution."""

from __future__ import annotations

import logging
import sqlite3
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Sequence

from .migrate import Migration, apply_migrations, schema_version, schema_versions

logger = logging.getLogger(__name__)


def _configure(conn: sqlite3.Connection) -> None:
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    conn.execute("PRAGMA synchronous = NORMAL")
    conn.execute("PRAGMA busy_timeout = 5000")
    conn.execute("PRAGMA temp_store = MEMORY")


class Database:
    def __init__(self, path: Path | str) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(
            self.path,
            timeout=10.0,
            isolation_level=None,
            check_same_thread=False,
        )
        _configure(conn)
        return conn

    @contextmanager
    def transaction(self, *, write: bool = True) -> Iterator[sqlite3.Connection]:
        conn = self.connect()
        try:
            for attempt in range(5):
                try:
                    conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
                    break
                except sqlite3.OperationalError as exc:
                    message = str(exc).lower()
                    transient = "readonly" in message or "locked" in message
                    if attempt == 4 or not transient:
                        raise
                    conn.close()
                    time.sleep(0.02 * (attempt + 1))
                    conn = self.connect()
            yield conn
            conn.execute("COMMIT")
        except Exception:
            try:
                conn.execute("ROLLBACK")
            except sqlite3.Error:
                pass
            raise
        finally:
            conn.close()

    @contextmanager
    def read(self) -> Iterator[sqlite3.Connection]:
        with self.transaction(write=False) as conn:
            yield conn

    def migrate(self, migrations: Sequence[Migration]) -> list[tuple[str, int]]:
        conn = self.connect()
        try:
            mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
            if str(mode).lower() != "wal":
                conn.execute("PRAGMA journal_mode = WAL")
        finally:
            conn.close()

        with self.transaction() as conn:
            applied = apply_migrations(conn, migrations)
        if applied:
            logger.info("applied migrations: %s", applied)
        return applied

    def schema_versions(self) -> dict[str, int]:
        with self.read() as conn:
            return schema_versions(conn)

    def schema_version(self, component: str = "app") -> int:
        with self.read() as conn:
            return schema_version(conn, component)

    def ping(self) -> bool:
        try:
            with self.read() as conn:
                conn.execute("SELECT 1").fetchone()
            return True
        except sqlite3.Error:
            return False

    def ensure_writable(self) -> None:
        try:
            with self.transaction() as conn:
                conn.execute("UPDATE system_params SET value = value WHERE 0")
        except sqlite3.OperationalError as exc:
            raise RuntimeError(f"Database is not writable: {self.path} ({exc})") from exc

    def size_bytes(self) -> int:
        return self.path.stat().st_size if self.path.exists() else 0

    def vacuum(self) -> None:
        conn = self.connect()
        try:
            conn.execute("VACUUM")
        finally:
            conn.close()
