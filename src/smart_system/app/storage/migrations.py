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

_APP_V2 = (
    """
    CREATE TABLE documents (
        id INTEGER PRIMARY KEY,
        course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        title TEXT NOT NULL CHECK (length(trim(title)) > 0),
        doc_type TEXT NOT NULL CHECK (doc_type IN ('md', 'txt')),
        status TEXT NOT NULL CHECK (
            status IN ('uploaded', 'processing', 'pending_review', 'published',
                       'rejected', 'process_failed', 'offline')
        ),
        content TEXT NOT NULL,
        char_count INTEGER NOT NULL CHECK (char_count >= 0),
        uploader_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE RESTRICT,
        reason TEXT NOT NULL DEFAULT '',
        retention_until TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        published_at TEXT
    )
    """,
    "CREATE INDEX ix_documents_course ON documents(course_id, status, id)",
    """
    CREATE TABLE chunks (
        id INTEGER PRIMARY KEY,
        document_id INTEGER NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
        seq INTEGER NOT NULL CHECK (seq >= 0),
        text TEXT NOT NULL,
        char_count INTEGER NOT NULL CHECK (char_count >= 0),
        UNIQUE (document_id, seq)
    )
    """,
    "CREATE INDEX ix_chunks_document ON chunks(document_id, seq)",
    """
    CREATE TABLE qa_records (
        id INTEGER PRIMARY KEY,
        course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        account_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        question TEXT NOT NULL,
        answer TEXT NOT NULL,
        refused INTEGER NOT NULL DEFAULT 0 CHECK (refused IN (0, 1)),
        score REAL NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX ix_qa_records_account ON qa_records(account_id, course_id, id)",
    """
    CREATE TABLE qa_citations (
        id INTEGER PRIMARY KEY,
        qa_id INTEGER NOT NULL REFERENCES qa_records(id) ON DELETE CASCADE,
        chunk_id INTEGER NOT NULL REFERENCES chunks(id) ON DELETE CASCADE,
        document_id INTEGER NOT NULL,
        document_title TEXT NOT NULL,
        snippet TEXT NOT NULL,
        score REAL NOT NULL,
        rank INTEGER NOT NULL
    )
    """,
    "CREATE INDEX ix_qa_citations_qa ON qa_citations(qa_id, rank)",
)

_APP_V3 = (
    "ALTER TABLE courses ADD COLUMN schedule TEXT NOT NULL DEFAULT ''",
)

APP_MIGRATIONS = (
    Migration("app", 1, "course_catalog", _APP_V1),
    Migration("app", 2, "course_content_and_qa", _APP_V2),
    Migration("app", 3, "course_schedule", _APP_V3),
)
MIGRATIONS = (*CORE_MIGRATIONS, *APP_MIGRATIONS)
