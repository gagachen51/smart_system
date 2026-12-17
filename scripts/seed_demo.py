#!/usr/bin/env python3
"""Insert synthetic examples for the course catalog and stage-4 demo content.

只写入带 ``DEMO-`` 前缀的课程、演示账号、成员关系与示例资料；可重复执行。
"""

import argparse
import sys
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from smart_system.app.domain import rules  # noqa: E402
from smart_system.app.domain.content import Document, DocumentStatus  # noqa: E402
from smart_system.app.domain.models import Role  # noqa: E402
from smart_system.app.service.container import build_context, load_settings  # noqa: E402
from smart_system.app.storage.content_repository import AppRepository  # noqa: E402
from smart_system.core.errors import Conflict  # noqa: E402

DEMO_PASSWORD = "Passw0rd!"
DEMO_ACCOUNTS = (
    ("demo-teacher", Role.TEACHER, "演示教师"),
    ("demo-student", Role.STUDENT, "演示学生"),
    ("demo-student-2", Role.STUDENT, "演示学生二"),
)
DEMO_COURSES = (
    ("DEMO-CS102", "数据库原理", "教学演示", "enrolled"),
    ("DEMO-SE101", "软件工程", "教学演示", "public"),
)
DEMO_MEMBERS = (
    ("DEMO-CS102", "demo-teacher", "teacher"),
    ("DEMO-SE101", "demo-teacher", "teacher"),
    ("DEMO-CS102", "demo-student", "student"),
)
DEMO_DOCUMENTS = (
    (
        "DEMO-SE101",
        "软件工程复习要点",
        "md",
        DocumentStatus.PUBLISHED,
        "软件需求分析是需求工程的核心环节，需要获取、分析、规格说明与验证需求。\n\n"
        "需求规格说明书需要描述功能需求和非功能需求，并保持可验证。\n\n"
        "软件测试用例设计遵循覆盖原则，需要覆盖正常、边界与异常路径。",
    ),
    (
        "DEMO-CS102",
        "数据库索引讲义",
        "md",
        DocumentStatus.PUBLISHED,
        "数据库索引用于加速查询，常见结构包括 B+ 树索引与哈希索引。\n\n"
        "创建索引会占用额外存储，并影响写入性能，需要按查询模式设计。",
    ),
    (
        "DEMO-CS102",
        "事务隔离级别（待审核）",
        "md",
        DocumentStatus.PENDING_REVIEW,
        "事务隔离级别包括读未提交、读已提交、可重复读与可串行化。",
    ),
)


def main() -> int:
    parser = argparse.ArgumentParser(description="Install sample courses and content in a local demo database")
    parser.add_argument("--db", help="Database path override")
    args = parser.parse_args()
    settings = load_settings(args.db)
    if settings.is_production or not settings.demo_mode:
        parser.error("Demo seed requires development/test and SMART_SYSTEM_DEMO_MODE=true")

    context = build_context(settings)
    context.initialize()
    with context.db.transaction() as connection:
        connection.executemany(
            """
            INSERT INTO courses (code, name, term, visibility) VALUES (?, ?, ?, ?)
            ON CONFLICT(code) DO NOTHING
            """,
            DEMO_COURSES,
        )

    for account_id, role, display_name in DEMO_ACCOUNTS:
        try:
            context.create_account(
                account_id,
                DEMO_PASSWORD,
                role=role,
                display_name=display_name,
                must_change_password=False,
            )
        except Conflict:
            pass

    now = datetime.now().replace(microsecond=0)
    with context.db.transaction() as connection:
        repository = AppRepository(connection)
        for course_code, account_id, relation in DEMO_MEMBERS:
            course = repository.get_course_by_code(course_code)
            if course is not None:
                repository.add_member(course.id, account_id, relation)

        created_documents = 0
        created_chunks = 0
        for course_code, title, doc_type, status, content in DEMO_DOCUMENTS:
            course = repository.get_course_by_code(course_code)
            if course is None:
                continue
            if any(
                document.title == title for document in repository.list_documents(course.id)
            ):
                continue
            chunks = rules.chunk_text(content)
            effective_status = (
                status if chunks else DocumentStatus.PROCESS_FAILED
            )
            document = Document(
                id=0,
                course_id=course.id,
                title=title,
                doc_type=doc_type,
                status=effective_status,
                content=content,
                char_count=len(content),
                uploader_id="demo-teacher",
                reason="",
                retention_until=now + timedelta(days=rules.RETENTION_DAYS),
                created_at=now,
                updated_at=now,
                published_at=now if effective_status == DocumentStatus.PUBLISHED else None,
            )
            document_id = repository.insert_document(document)
            created_documents += 1
            for index, text in enumerate(chunks):
                repository.insert_chunk(document_id, index, text, len(text))
            created_chunks += len(chunks)

    print("DEMO_COURSES_READY=true")
    print(f"DEMO_ACCOUNTS_READY={len(DEMO_ACCOUNTS)}")
    print(f"DEMO_DOCUMENTS_READY={created_documents}")
    print(f"DEMO_CHUNKS_READY={created_chunks}")
    print(f"DEMO_PASSWORD={DEMO_PASSWORD}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
