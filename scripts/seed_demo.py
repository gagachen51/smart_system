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
    ("DEMO-CS102", "数据库原理", "教学演示", "enrolled", "周一 1-2 节"),
    ("DEMO-SE101", "软件工程", "教学演示", "public", "周二 3-4 节"),
    ("DEMO-DS201", "数据结构", "教学演示", "enrolled", "周三 1-2 节"),
    ("DEMO-OS301", "操作系统", "教学演示", "public", "周四 3-4 节"),
    ("DEMO-NET401", "计算机网络", "教学演示", "enrolled", "周五 1-2 节"),
)
DEMO_MEMBERS = (
    ("DEMO-CS102", "demo-teacher", "teacher"),
    ("DEMO-SE101", "demo-teacher", "teacher"),
    ("DEMO-DS201", "demo-teacher", "teacher"),
    ("DEMO-OS301", "demo-teacher", "teacher"),
    ("DEMO-NET401", "demo-teacher", "teacher"),
    ("DEMO-CS102", "demo-student", "student"),
    ("DEMO-DS201", "demo-student", "student"),
    ("DEMO-NET401", "demo-student-2", "student"),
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
        "DEMO-SE101",
        "需求分析阶段交付物",
        "md",
        DocumentStatus.PUBLISHED,
        "需求分析阶段需要产出需求规格说明书、用例模型与数据字典。\n\n"
        "需求规格说明书应描述功能需求、非功能需求与约束条件。\n\n"
        "需求评审通过后形成需求基线，之后的变更需要走变更控制流程。",
    ),
    (
        "DEMO-SE101",
        "软件测试基础（待审核）",
        "md",
        DocumentStatus.PENDING_REVIEW,
        "软件测试分为单元测试、集成测试、系统测试与验收测试四个层次。\n\n"
        "黑盒测试关注输入输出，白盒测试关注内部逻辑与覆盖。\n\n"
        "等价类划分与边界值分析是常用的测试用例设计方法。",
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
    (
        "DEMO-CS102",
        "SQL 查询优化要点",
        "md",
        DocumentStatus.PUBLISHED,
        "查询优化器会根据统计信息选择执行计划。\n\n"
        "为高频查询条件建立合适的索引可以显著减少扫描行数。\n\n"
        "避免在索引列上使用函数或隐式类型转换，否则索引可能失效。",
    ),
    (
        "DEMO-CS102",
        "范式与规范化（待审核）",
        "md",
        DocumentStatus.PENDING_REVIEW,
        "第一范式要求字段不可再分，第二范式消除部分依赖，第三范式消除传递依赖。\n\n"
        "反范式设计通过冗余换取读取性能，需要结合业务权衡。",
    ),
    (
        "DEMO-DS201",
        "线性表与链表",
        "md",
        DocumentStatus.PUBLISHED,
        "顺序表用连续存储支持随机访问，链表通过指针连接节点。\n\n"
        "单链表的插入与删除在已知前驱时是常数时间。\n\n"
        "双向链表与循环链表适合需要频繁双向遍历的场景。",
    ),
    (
        "DEMO-DS201",
        "二叉树遍历（待审核）",
        "md",
        DocumentStatus.PENDING_REVIEW,
        "二叉树的前序、中序、后序遍历分别按根左右、左根右、左右根的顺序访问。\n\n"
        "层序遍历借助队列按层访问节点。",
    ),
    (
        "DEMO-OS301",
        "进程与线程",
        "md",
        DocumentStatus.PUBLISHED,
        "进程是资源分配的基本单位，线程是 CPU 调度的基本单位。\n\n"
        "同一进程内的线程共享地址空间，通信开销小于进程间通信。\n\n"
        "进程切换需要保存与恢复上下文，开销高于线程切换。",
    ),
    (
        "DEMO-OS301",
        "死锁的四个必要条件",
        "md",
        DocumentStatus.PUBLISHED,
        "死锁产生的四个必要条件是互斥、占有并等待、不可抢占与循环等待。\n\n"
        "破坏任意一个必要条件即可避免死锁。\n\n"
        "银行家算法通过安全性检查避免进入不安全状态。",
    ),
    (
        "DEMO-NET401",
        "TCP 三次握手与四次挥手",
        "md",
        DocumentStatus.PUBLISHED,
        "TCP 建立连接需要三次握手：SYN、SYN+ACK、ACK。\n\n"
        "释放连接需要四次挥手，支持半关闭状态。\n\n"
        "三次握手可以确认双方收发能力并协商初始序列号。",
    ),
    (
        "DEMO-NET401",
        "HTTP 与 HTTPS 的区别（待审核）",
        "md",
        DocumentStatus.PENDING_REVIEW,
        "HTTPS 在 HTTP 与 TCP 之间增加了 TLS 层，提供加密、认证与完整性保护。\n\n"
        "HTTPS 默认端口为 443，HTTP 默认端口为 80。",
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
            INSERT INTO courses (code, name, term, visibility, schedule) VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(code) DO NOTHING
            """,
            DEMO_COURSES,
        )
        connection.executemany(
            "UPDATE courses SET schedule = ? WHERE code = ? AND (schedule IS NULL OR trim(schedule) = '')",
            [(schedule, code) for code, _name, _term, _visibility, schedule in DEMO_COURSES],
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
