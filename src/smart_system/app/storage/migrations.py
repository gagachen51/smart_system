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

# v4：总 Agent + 课程工作区 + 会话消息 + 课表 + 混合检索向量。
_APP_V4 = (
    """
    CREATE TABLE IF NOT EXISTS workspaces (
        id INTEGER PRIMARY KEY,
        account_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        name TEXT NOT NULL CHECK (length(trim(name)) > 0),
        include_timetable INTEGER NOT NULL DEFAULT 1 CHECK (include_timetable IN (0, 1)),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_workspaces_account ON workspaces(account_id, id)",
    """
    CREATE TABLE IF NOT EXISTS workspace_courses (
        workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
        course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        PRIMARY KEY (workspace_id, course_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS workspace_notes (
        id INTEGER PRIMARY KEY,
        workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
        account_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        title TEXT NOT NULL CHECK (length(trim(title)) > 0),
        content TEXT NOT NULL CHECK (length(trim(content)) > 0),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_workspace_notes_workspace ON workspace_notes(workspace_id, id)",
    """
    CREATE TABLE IF NOT EXISTS note_chunks (
        id INTEGER PRIMARY KEY,
        note_id INTEGER NOT NULL REFERENCES workspace_notes(id) ON DELETE CASCADE,
        workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
        seq INTEGER NOT NULL CHECK (seq >= 0),
        text TEXT NOT NULL,
        char_count INTEGER NOT NULL CHECK (char_count >= 0),
        UNIQUE (note_id, seq)
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_note_chunks_workspace ON note_chunks(workspace_id, id)",
    """
    CREATE TABLE IF NOT EXISTS embedding_index (
        source_type TEXT NOT NULL CHECK (source_type IN ('document', 'note')),
        source_id INTEGER NOT NULL,
        signature TEXT NOT NULL,
        dim INTEGER NOT NULL CHECK (dim > 0),
        updated_at TEXT NOT NULL,
        PRIMARY KEY (source_type, source_id)
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS model_providers (
        id INTEGER PRIMARY KEY,
        owner_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        name TEXT NOT NULL CHECK (length(trim(name)) > 0),
        kind TEXT NOT NULL CHECK (kind IN ('chat', 'embedding', 'rerank')),
        provider_type TEXT NOT NULL DEFAULT 'openai_compatible'
            CHECK (provider_type IN ('openai_compatible', 'rerank_http')),
        base_url TEXT NOT NULL CHECK (length(trim(base_url)) > 0),
        api_key_enc TEXT NOT NULL DEFAULT '',
        model TEXT NOT NULL CHECK (length(trim(model)) > 0),
        extra_json TEXT NOT NULL DEFAULT '{}',
        is_default INTEGER NOT NULL DEFAULT 0 CHECK (is_default IN (0, 1)),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_model_providers_owner ON model_providers(owner_id, kind, is_default, id)",
    """
    CREATE TABLE IF NOT EXISTS conversations (
        id INTEGER PRIMARY KEY,
        workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
        account_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        title TEXT NOT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_conversations_account ON conversations(account_id, updated_at DESC, id DESC)",
    """
    CREATE TABLE IF NOT EXISTS messages (
        id INTEGER PRIMARY KEY,
        conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
        role TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system', 'tool')),
        content TEXT NOT NULL,
        mode TEXT NOT NULL DEFAULT '',
        meta_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_messages_conversation ON messages(conversation_id, id)",
    """
    CREATE TABLE IF NOT EXISTS message_citations (
        id INTEGER PRIMARY KEY,
        message_id INTEGER NOT NULL REFERENCES messages(id) ON DELETE CASCADE,
        chunk_id INTEGER,
        note_chunk_id INTEGER,
        document_id INTEGER,
        course_id INTEGER,
        course_name TEXT NOT NULL DEFAULT '',
        source_type TEXT NOT NULL DEFAULT 'document',
        document_title TEXT NOT NULL,
        snippet TEXT NOT NULL,
        score REAL NOT NULL,
        rank INTEGER NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_message_citations_message ON message_citations(message_id, rank)",
    """
    CREATE TABLE IF NOT EXISTS timetable_entries (
        id INTEGER PRIMARY KEY,
        account_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        course_name TEXT NOT NULL CHECK (length(trim(course_name)) > 0),
        weekday INTEGER NOT NULL CHECK (weekday BETWEEN 1 AND 7),
        start_period INTEGER,
        end_period INTEGER,
        start_time TEXT NOT NULL DEFAULT '',
        end_time TEXT NOT NULL DEFAULT '',
        location TEXT NOT NULL DEFAULT '',
        teacher TEXT NOT NULL DEFAULT '',
        weeks TEXT NOT NULL DEFAULT '',
        note TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_timetable_account ON timetable_entries(account_id, weekday, start_period, id)",
)

# v5：自定义课程库（我的课程）+ Agent 关联自定义课程 + 引用来源扩展。
_APP_V5 = (
    """
    CREATE TABLE IF NOT EXISTS user_courses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        name TEXT NOT NULL CHECK (length(trim(name)) > 0),
        code TEXT NOT NULL DEFAULT '',
        term TEXT NOT NULL DEFAULT '',
        description TEXT NOT NULL DEFAULT '',
        content TEXT NOT NULL DEFAULT '',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_user_courses_account ON user_courses(account_id, id)",
    """
    CREATE TABLE IF NOT EXISTS user_course_chunks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_course_id INTEGER NOT NULL REFERENCES user_courses(id) ON DELETE CASCADE,
        seq INTEGER NOT NULL CHECK (seq >= 0),
        text TEXT NOT NULL,
        char_count INTEGER NOT NULL CHECK (char_count >= 0),
        UNIQUE (user_course_id, seq)
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_user_course_chunks_course ON user_course_chunks(user_course_id, id)",
    """
    CREATE TABLE IF NOT EXISTS workspace_custom_courses (
        workspace_id INTEGER NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
        user_course_id INTEGER NOT NULL REFERENCES user_courses(id) ON DELETE CASCADE,
        PRIMARY KEY (workspace_id, user_course_id)
    )
    """,
    "ALTER TABLE embedding_index RENAME TO embedding_index_v4",
    """
    CREATE TABLE embedding_index (
        source_type TEXT NOT NULL CHECK (source_type IN ('document', 'note', 'custom')),
        source_id INTEGER NOT NULL,
        signature TEXT NOT NULL,
        dim INTEGER NOT NULL CHECK (dim > 0),
        updated_at TEXT NOT NULL,
        PRIMARY KEY (source_type, source_id)
    )
    """,
    "INSERT INTO embedding_index (source_type, source_id, signature, dim, updated_at) "
    "SELECT source_type, source_id, signature, dim, updated_at FROM embedding_index_v4",
    "DROP TABLE embedding_index_v4",
    "ALTER TABLE message_citations ADD COLUMN custom_chunk_id INTEGER",
)

# v6：校历（学期第一周开始日期 / 总周数 / 周次校准）与作息时间表（每节课起止 / 课间 / 午休 / 每天节数）。
_APP_V6 = (
    """
    CREATE TABLE IF NOT EXISTS academic_terms (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id TEXT NOT NULL UNIQUE REFERENCES core_accounts(id) ON DELETE CASCADE,
        name TEXT NOT NULL DEFAULT '本学期' CHECK (length(trim(name)) > 0),
        start_date TEXT NOT NULL CHECK (length(start_date) = 10),
        total_weeks INTEGER NOT NULL DEFAULT 20 CHECK (total_weeks BETWEEN 1 AND 30),
        week_offset INTEGER NOT NULL DEFAULT 0 CHECK (week_offset BETWEEN -10 AND 10),
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS bell_schedules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id TEXT NOT NULL UNIQUE REFERENCES core_accounts(id) ON DELETE CASCADE,
        name TEXT NOT NULL DEFAULT '默认作息' CHECK (length(trim(name)) > 0),
        day_start TEXT NOT NULL DEFAULT '08:00',
        class_minutes INTEGER NOT NULL DEFAULT 45 CHECK (class_minutes BETWEEN 25 AND 180),
        break_minutes INTEGER NOT NULL DEFAULT 10 CHECK (break_minutes BETWEEN 0 AND 60),
        lunch_after_period INTEGER NOT NULL DEFAULT 4 CHECK (lunch_after_period BETWEEN 0 AND 16),
        lunch_minutes INTEGER NOT NULL DEFAULT 90 CHECK (lunch_minutes BETWEEN 0 AND 300),
        periods_per_day INTEGER NOT NULL DEFAULT 12 CHECK (periods_per_day BETWEEN 1 AND 16),
        periods_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL
    )
    """,
)

# v7：新手导览完成状态（按账号持久化，完成/跳过后不重复自动弹出）。
_APP_V7 = (
    "ALTER TABLE account_profiles ADD COLUMN tour_completed_version INTEGER NOT NULL DEFAULT 0",
    "ALTER TABLE account_profiles ADD COLUMN tour_completed_at TEXT",
)

# v8：平台默认检索模型（向量 / 重排，免费模型由运维统一接入，用户可覆盖）
# 与课程邀请码（教师自助开课，学生凭码或公开课加入）。
_APP_V8 = (
    """
    CREATE TABLE IF NOT EXISTS platform_providers (
        kind TEXT PRIMARY KEY CHECK (kind IN ('embedding', 'rerank')),
        name TEXT NOT NULL CHECK (length(trim(name)) > 0),
        provider_type TEXT NOT NULL DEFAULT 'openai_compatible'
            CHECK (provider_type IN ('openai_compatible', 'rerank_http')),
        base_url TEXT NOT NULL CHECK (length(trim(base_url)) > 0),
        api_key_enc TEXT NOT NULL DEFAULT '',
        model TEXT NOT NULL CHECK (length(trim(model)) > 0),
        extra_json TEXT NOT NULL DEFAULT '{}',
        enabled INTEGER NOT NULL DEFAULT 1 CHECK (enabled IN (0, 1)),
        updated_at TEXT NOT NULL
    )
    """,
    "ALTER TABLE courses ADD COLUMN invite_code TEXT NOT NULL DEFAULT ''",
    "CREATE UNIQUE INDEX IF NOT EXISTS ux_courses_invite_code ON courses(invite_code) WHERE invite_code <> ''",
)

# v9：资料缺口反馈闭环（学生反馈课程资料未覆盖的问题，教师查看并补充）
# 与课程自测（基于课程资料生成的测验 + 作答记录，用于错题本）。
_APP_V9 = (
    """
    CREATE TABLE IF NOT EXISTS question_gaps (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        student_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        question TEXT NOT NULL CHECK (length(trim(question)) > 0),
        note TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'resolved')),
        created_at TEXT NOT NULL,
        resolved_at TEXT,
        resolved_by TEXT
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_question_gaps_course ON question_gaps(course_id, status, id)",
    """
    CREATE TABLE IF NOT EXISTS quizzes (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        workspace_id INTEGER REFERENCES workspaces(id) ON DELETE SET NULL,
        title TEXT NOT NULL,
        topic TEXT NOT NULL DEFAULT '',
        questions_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_quizzes_account ON quizzes(account_id, workspace_id, id)",
    """
    CREATE TABLE IF NOT EXISTS quiz_attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        quiz_id INTEGER NOT NULL REFERENCES quizzes(id) ON DELETE CASCADE,
        account_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        score INTEGER NOT NULL DEFAULT 0,
        total INTEGER NOT NULL DEFAULT 0,
        answers_json TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_quiz_attempts_account ON quiz_attempts(account_id, quiz_id, id)",
)

# v10：对话附件（主页聊天框上传 Word / PDF / PPT / Excel / TXT / 音视频，自动解析转写后
# 作为会话级临时资料参与检索与引用；向量索引表扩展 source_type='attachment'）。
_APP_V10 = (
    """
    CREATE TABLE IF NOT EXISTS conversation_attachments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
        filename TEXT NOT NULL CHECK (length(trim(filename)) > 0),
        kind TEXT NOT NULL DEFAULT 'text',
        mime TEXT NOT NULL DEFAULT '',
        size INTEGER NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'ready' CHECK (status IN ('ready', 'failed')),
        text_chars INTEGER NOT NULL DEFAULT 0,
        chunk_count INTEGER NOT NULL DEFAULT 0,
        error TEXT NOT NULL DEFAULT '',
        detail_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_conversation_attachments_conversation "
    "ON conversation_attachments(conversation_id, id)",
    """
    CREATE TABLE IF NOT EXISTS attachment_chunks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        attachment_id INTEGER NOT NULL REFERENCES conversation_attachments(id) ON DELETE CASCADE,
        account_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        conversation_id INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
        chunk_index INTEGER NOT NULL DEFAULT 0,
        text TEXT NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_attachment_chunks_conversation ON attachment_chunks(conversation_id, id)",
    "ALTER TABLE embedding_index RENAME TO embedding_index_v9",
    """
    CREATE TABLE embedding_index (
        source_type TEXT NOT NULL CHECK (source_type IN ('document', 'note', 'custom', 'attachment')),
        source_id INTEGER NOT NULL,
        signature TEXT NOT NULL,
        dim INTEGER NOT NULL CHECK (dim > 0),
        updated_at TEXT NOT NULL,
        PRIMARY KEY (source_type, source_id)
    )
    """,
    "INSERT INTO embedding_index (source_type, source_id, signature, dim, updated_at) "
    "SELECT source_type, source_id, signature, dim, updated_at FROM embedding_index_v9",
    "DROP TABLE embedding_index_v9",
    "ALTER TABLE message_citations ADD COLUMN attachment_chunk_id INTEGER",
)

# v11：课程资料原文件（教师上传课件文件，学生可预览/下载）、教师课程 Agent、
# AI 作业（教师 Agent 出题并发布 → 学生作答/边做边问 Agent → 教师 Agent 批改与讲解报告）
# 以及站内通知。
_APP_V11 = (
    "ALTER TABLE documents ADD COLUMN file_name TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE documents ADD COLUMN mime TEXT NOT NULL DEFAULT ''",
    "ALTER TABLE documents ADD COLUMN file_size INTEGER NOT NULL DEFAULT 0",
    """
    CREATE TABLE IF NOT EXISTS document_files (
        document_id INTEGER PRIMARY KEY REFERENCES documents(id) ON DELETE CASCADE,
        content BLOB NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    """
    CREATE TABLE IF NOT EXISTS assignments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL REFERENCES courses(id) ON DELETE CASCADE,
        teacher_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        workspace_id INTEGER REFERENCES workspaces(id) ON DELETE SET NULL,
        title TEXT NOT NULL CHECK (length(trim(title)) > 0),
        instructions TEXT NOT NULL DEFAULT '',
        questions_json TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'draft' CHECK (status IN ('draft', 'published', 'closed')),
        report_md TEXT NOT NULL DEFAULT '',
        report_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL,
        published_at TEXT,
        updated_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_assignments_course ON assignments(course_id, status, id)",
    """
    CREATE TABLE IF NOT EXISTS assignment_attempts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        assignment_id INTEGER NOT NULL REFERENCES assignments(id) ON DELETE CASCADE,
        student_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        answers_json TEXT NOT NULL,
        score REAL NOT NULL DEFAULT 0,
        total REAL NOT NULL DEFAULT 0,
        objective_score REAL NOT NULL DEFAULT 0,
        objective_total REAL NOT NULL DEFAULT 0,
        status TEXT NOT NULL DEFAULT 'submitted' CHECK (status IN ('submitted', 'graded')),
        agent_used INTEGER NOT NULL DEFAULT 0,
        agent_logs_json TEXT NOT NULL DEFAULT '[]',
        grading_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL,
        graded_at TEXT,
        UNIQUE(assignment_id, student_id)
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_assignment_attempts_assignment ON assignment_attempts(assignment_id, id)",
    """
    CREATE TABLE IF NOT EXISTS assignment_agent_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        assignment_id INTEGER NOT NULL REFERENCES assignments(id) ON DELETE CASCADE,
        student_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        question_index INTEGER,
        question TEXT NOT NULL,
        answer TEXT NOT NULL DEFAULT '',
        mode TEXT NOT NULL DEFAULT 'rag',
        citations_json TEXT NOT NULL DEFAULT '[]',
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_assignment_agent_logs_assignment "
    "ON assignment_agent_logs(assignment_id, student_id, id)",
    """
    CREATE TABLE IF NOT EXISTS notifications (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        kind TEXT NOT NULL DEFAULT 'assignment',
        title TEXT NOT NULL,
        body TEXT NOT NULL DEFAULT '',
        link_json TEXT NOT NULL DEFAULT '{}',
        read_at TEXT,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_notifications_account ON notifications(account_id, read_at, id)",
    """
    CREATE TABLE IF NOT EXISTS lecture_decks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id TEXT NOT NULL REFERENCES core_accounts(id) ON DELETE CASCADE,
        course_id INTEGER REFERENCES courses(id) ON DELETE SET NULL,
        workspace_id INTEGER REFERENCES workspaces(id) ON DELETE SET NULL,
        title TEXT NOT NULL,
        slides_json TEXT NOT NULL,
        file_name TEXT NOT NULL DEFAULT '',
        file_size INTEGER NOT NULL DEFAULT 0,
        pptx_blob BLOB NOT NULL,
        created_at TEXT NOT NULL
    )
    """,
    "CREATE INDEX IF NOT EXISTS ix_lecture_decks_account ON lecture_decks(account_id, id)",
)

APP_MIGRATIONS = (
    Migration("app", 1, "course_catalog", _APP_V1),
    Migration("app", 2, "course_content_and_qa", _APP_V2),
    Migration("app", 3, "parallel_module_contracts", _APP_V3),
    Migration("app", 4, "agent_workspace_rag", _APP_V4),
    Migration("app", 5, "custom_courses_and_library", _APP_V5),
    Migration("app", 6, "academic_term_and_bell_schedule", _APP_V6),
    Migration("app", 7, "onboarding_tour_state", _APP_V7),
    Migration("app", 8, "platform_defaults_and_course_invites", _APP_V8),
    Migration("app", 9, "question_gaps_and_quizzes", _APP_V9),
    Migration("app", 10, "conversation_attachments", _APP_V10),
    Migration("app", 11, "documents_files_assignments_notifications", _APP_V11),
)
MIGRATIONS = (*CORE_MIGRATIONS, *APP_MIGRATIONS)
