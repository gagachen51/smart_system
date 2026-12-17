"""Initial migrations for the course catalog and role profiles."""

from ...core.db.core_migrations import CORE_MIGRATIONS
from ...core.db.migrate import Migration

_APP_V1 = (
    """
    CREATE TABLE account_profiles (
        account_id TEXT PRIMARY KEY REFERENCES core_accounts(id) ON DELETE CASCADE,
        role TEXT NOT NULL CHECK (role IN ('student', 'teacher', 'admin')),
        display_name TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE courses (
        id INTEGER PRIMARY KEY,
        code TEXT NOT NULL UNIQUE CHECK (length(trim(code)) > 0),
        name TEXT NOT NULL CHECK (length(trim(name)) > 0),
        term TEXT NOT NULL CHECK (length(trim(term)) > 0),
        visibility TEXT NOT NULL DEFAULT 'enrolled' CHECK (visibility IN ('enrolled', 'public'))
    )
    """,
    """
    CREATE TABLE course_members (
        course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        account_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        relation TEXT NOT NULL CHECK (relation IN ('student', 'teacher')),
        PRIMARY KEY (course_id, account_id, relation)
    )
    """,
    "CREATE INDEX ix_course_members_account ON course_members(account_id, relation, course_id)",
)

APP_MIGRATIONS = (Migration("app", 1, "course_catalog", _APP_V1),)
MIGRATIONS = (*CORE_MIGRATIONS, *APP_MIGRATIONS)
