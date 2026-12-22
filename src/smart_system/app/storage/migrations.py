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

# Phase 0 冻结：4 个并行模块所需的最小扩展（不含任何 P2 字段/表）。
# 只追加新版本，历史 v1/v2 不修改；默认参数与 app/domain/rules.py 的 PARAM_DEFAULTS 一致。
_APP_V3 = (
    """
    CREATE TABLE IF NOT EXISTS corrections (
        id INTEGER PRIMARY KEY,
        qa_id INTEGER NOT NULL REFERENCES qa_records(id) ON DELETE CASCADE,
        course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        submitter_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        err_type TEXT NOT NULL,
        note TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'pending'
            CHECK (status IN ('pending', 'accepted', 'rejected', 'closed')),
        closed_reason TEXT NOT NULL DEFAULT '',
        reviewer_id TEXT REFERENCES core_accounts(id) ON DELETE SET NULL,
        review_note TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        reviewed_at TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_corrections_qa ON corrections(qa_id)",
    "CREATE INDEX IF NOT EXISTS ix_corrections_course ON corrections(course_id, status, id)",
    """
    CREATE TABLE IF NOT EXISTS faqs (
        id INTEGER PRIMARY KEY,
        course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        question TEXT NOT NULL,
        answer TEXT NOT NULL,
        keywords_json TEXT NOT NULL DEFAULT '[]',
        enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
        created_by TEXT REFERENCES core_accounts(id) ON DELETE SET NULL,
        updated_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_faqs_course ON faqs(course_id, enabled, id)",
    "ALTER TABLE account_profiles ADD COLUMN quota_date TEXT",
    "ALTER TABLE account_profiles ADD COLUMN quota_used INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE qa_records ADD COLUMN status TEXT NOT NULL DEFAULT 'answered' "
    "CHECK (status IN ('answered', 'refused', 'correcting'))",
    "ALTER TABLE qa_records ADD COLUMN source TEXT NOT NULL DEFAULT 'generated'",
    "ALTER TABLE qa_records ADD COLUMN unanswered_disposition TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE qa_records ADD COLUMN degraded INTEGER NOT NULL DEFAULT 0 CHECK (degraded IN (0, 1))",
    "ALTER TABLE qa_records ADD COLUMN rewritten_query TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE qa_records ADD COLUMN first_token_ms INTEGER",
    "ALTER TABLE qa_records ADD COLUMN total_ms INTEGER",
    "ALTER TABLE qa_records ADD COLUMN revised INTEGER NOT NULL DEFAULT 0 CHECK (revised IN (0, 1))",
    "UPDATE qa_records SET status = 'refused' WHERE refused = 1 AND status = 'answered'",
    "ALTER TABLE chunks ADD COLUMN version INTEGER NOT NULL DEFAULT 1",
    "ALTER TABLE documents ADD COLUMN processing_stage TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE documents ADD COLUMN failure_stage TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE documents ADD COLUMN processing_started_at TEXT",
    "INSERT OR IGNORE INTO system_params(code, value, updated_at, updated_by) "
    "VALUES ('sim_threshold', '0.34', datetime('now', 'localtime'), 'system')",
    "INSERT OR IGNORE INTO system_params(code, value, updated_at, updated_by) "
    "VALUES ('top_k', '5', datetime('now', 'localtime'), 'system')",
    "INSERT OR IGNORE INTO system_params(code, value, updated_at, updated_by) "
    "VALUES ('daily_quota', '20', datetime('now', 'localtime'), 'system')",
    "INSERT OR IGNORE INTO system_params(code, value, updated_at, updated_by) "
    "VALUES ('question_max_len', '500', datetime('now', 'localtime'), 'system')",
    "INSERT OR IGNORE INTO system_params(code, value, updated_at, updated_by) "
    "VALUES ('hybrid_vector_weight', '0.6', datetime('now', 'localtime'), 'system')",
    "INSERT OR IGNORE INTO system_params(code, value, updated_at, updated_by) "
    "VALUES ('hybrid_bm25_weight', '0.4', datetime('now', 'localtime'), 'system')",
    "INSERT OR IGNORE INTO system_params(code, value, updated_at, updated_by) "
    "VALUES ('correction_window_days', '7', datetime('now', 'localtime'), 'system')",
    "INSERT OR IGNORE INTO system_params(code, value, updated_at, updated_by) "
    "VALUES ('chunk_size', '600', datetime('now', 'localtime'), 'system')",
    "INSERT OR IGNORE INTO system_params(code, value, updated_at, updated_by) "
    "VALUES ('chunk_min', '50', datetime('now', 'localtime'), 'system')",
    "INSERT OR IGNORE INTO system_params(code, value, updated_at, updated_by) "
    "VALUES ('chunk_overlap', '50', datetime('now', 'localtime'), 'system')",
)

APP_MIGRATIONS = (
    Migration("app", 1, "course_catalog", _APP_V1),
    Migration("app", 2, "course_content_and_qa", _APP_V2),
    Migration("app", 3, "parallel_module_contracts", _APP_V3),
)
MIGRATIONS = (*CORE_MIGRATIONS, *APP_MIGRATIONS)
