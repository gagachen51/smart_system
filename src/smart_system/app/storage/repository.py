"""SQLite persistence inside a caller-owned transaction."""

from datetime import datetime
from sqlite3 import Connection

from ..domain.models import AccountProfile, Course, Role, Visibility


class SqliteRepository:
    def __init__(self, connection: Connection) -> None:
        self.connection = connection

    def get_profile(self, account_id: str) -> AccountProfile | None:
        row = self.connection.execute(
            "SELECT account_id, role, display_name FROM account_profiles WHERE account_id = ?",
            (account_id,),
        ).fetchone()
        if row is None:
            return None
        return AccountProfile(row["account_id"], Role(row["role"]), row["display_name"])

    def save_profile(self, profile: AccountProfile, *, now: datetime) -> None:
        timestamp = now.isoformat(timespec="seconds")
        self.connection.execute(
            """
            INSERT INTO account_profiles (account_id, role, display_name, created_at, updated_at)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(account_id) DO UPDATE SET
                role = excluded.role,
                display_name = excluded.display_name,
                updated_at = excluded.updated_at
            """,
            (profile.account_id, profile.role, profile.display_name, timestamp, timestamp),
        )

    def list_courses(self) -> list[Course]:
        rows = self.connection.execute(
            "SELECT id, code, name, term, visibility, schedule FROM courses ORDER BY code"
        )
        return [
            Course(
                row["id"],
                row["code"],
                row["name"],
                row["term"],
                Visibility(row["visibility"]),
                row["schedule"],
            )
            for row in rows
        ]

    def member_course_ids(self, account_id: str, relation: Role) -> set[int]:
        rows = self.connection.execute(
            "SELECT course_id FROM course_members WHERE account_id = ? AND relation = ?",
            (account_id, relation),
        )
        return {row["course_id"] for row in rows}
