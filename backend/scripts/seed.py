"""一键建库与种子初始化（D1 并行解耦契约）。

用法（在项目根目录）：
    python backend/scripts/seed.py

行为：
1. 删除本地 SQLite 数据库与 Chroma 目录（仅 sqlite 模式）；
2. Base.metadata.create_all() 建 11 张核心表；
3. 写入 2 门课程、7 个账号、7 份资料、22 个切片、2 条 FAQ、系统参数与审计种子；
4. 将 22 个切片写入本地 Chroma collection（确定性占位向量，真实链路后续替换为 Embedding API）。

注意：本脚本仅用于开发/演示；不连接真实 CAS/教务/LLM。
"""

from __future__ import annotations

import hashlib
import math
import shutil
import sys
from datetime import date, datetime
from pathlib import Path

# 允许 `python backend/scripts/seed.py` 直接运行
ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

import bcrypt  # noqa: E402
import chromadb  # noqa: E402

from app.db import DATABASE_URL, DATA_DIR, SessionLocal, engine  # noqa: E402
from app.domain.constants import DEFAULT_PARAMS, DOC_STATUS  # noqa: E402
from app.models import (  # noqa: E402
    AuditLog,
    Chunk,
    Course,
    CourseMember,
    Document,
    Faq,
    SystemParam,
    User,
)

SEED_PASSWORD = "Passw0rd!"
CHROMA_DIR = DATA_DIR / "chroma"
CHROMA_COLLECTION = "course_chunks"


# ---------------------------------------------------------------------------
# 种子文本：7 份资料、22 个切片
# ---------------------------------------------------------------------------
D1_PARAS = [
    "需求分析的任务是确定系统必须完成哪些工作，也就是准确回答“系统必须做什么”的问题，而不是回答“系统应当如何实现”。需求分析的用户是开发者与客户双方：客户负责澄清业务目标，开发者负责把业务语言转译为可实现的系统行为。需求获取的常用方法包括用户访谈、问卷调查、现场观察与原型法。",
    "结构化分析方法使用数据流图（DFD）描述系统的加工与数据流动，配合数据字典对数据流、数据存储与加工逻辑进行规范化定义。数据流图需要自顶向下分层细化，顶层图描述系统与外部实体的边界，下层图对上层图中的加工继续分解，分解时必须保持父图与子图的平衡。",
    "实体联系图（ER 图）用于建立数据模型，描述实体、属性与实体之间的联系，是数据库设计的重要依据。绘制 ER 图时需要消除冗余联系、统一命名规范，并区分一对一、一对多与多对多三类联系。",
    "用例图描述参与者与用例之间的关系，每个用例对应参与者的一次完整交互场景。用例之间可以存在包含、扩展与泛化关系，用例的详细流程通常配合活动图或场景描述进行补充。",
    "需求验证通过需求评审进行，评审需要检查需求的正确性、完整性、一致性与可行性，并为每条验收标准确定可检验的判定方式。评审应当在需求基线建立之前完成，评审结论与修改意见需要形成书面记录并由相关方确认。",
    "需求管理建立需求基线，通过变更控制委员会处理需求变更，并使用需求跟踪矩阵维护需求与设计、测试之间的双向追踪关系。需求变更控制要求所有变更经过提出、评估、批准或拒绝的流程，未经批准的变更不得进入需求基线。",
    "需求阶段的风险包括需求不完整、需求含糊与需求频繁变更。项目计划中应为需求确认与评审预留时间，并在里程碑处重新核对需求基线。需求阶段的常见错误包括把设计混入需求、遗漏非功能需求与验收标准不可检验。",
]

D2_PARAS = [
    "需求规格说明书的编写应当满足无歧义、可验证、可追踪的基本要求：每条需求应给出唯一编号与来源，避免“等、相关、尽量”这类不可检验的措辞，使用“系统应支持……”的规范句式，并关联对应的用例编号。",
    "非功能需求应给出可观察的指标与检验方法，例如性能指标应明确响应时间与统计口径（如 95 分位），安全指标应明确权限校验的位置与失败处理。验收标准应与需求一一对应，说明在什么初始条件下执行什么操作应当观察到什么结果。",
    "需求优先级可以采用 MoSCoW 方法划分：P0 必须实现、P1 应该实现、P2 可以延后。优先级划分应结合课程周期、团队规模与依赖关系，避免把二期扩展误写为一期承诺。",
    "需求追踪矩阵应把需求、用例、规则、状态转换、场景走查、原型验证与图模型关联起来，确保每条需求都能找到实现与验证位置；矩阵中的编号必须与正文、图表和测试用例保持同一套编号体系。",
]

D3_PARAS = [
    "总体设计的任务是把需求转化为系统的体系结构，确定模块划分与模块之间的关系，并产出总体设计说明书供评审。模块化设计遵循高内聚、低耦合的原则：耦合类型从弱到强包括数据耦合、标记耦合、控制耦合、公共耦合与内容耦合。",
    "层次结构图（H 图）描述模块调用的层次关系，HIPO 图在此基础上补充每个模块的输入、处理与输出说明。面向数据流的设计方法把数据流图映射为模块结构，变换流与事务流分别对应不同的映射策略。",
]

D4_PARAS = []  # 解析失败，无切片

D5_PARAS = [
    "（2024 旧版）需求分析要点：获取需求的方法包括访谈、问卷、观察与原型法。旧版讲义中“需求验证”一节与本学期教材不一致。旧版讲义已停止使用，仅作历史归档。",
]

D6_PARAS = [
    "软件测试的目的在于以尽可能少的代价发现程序中尽可能多的错误。测试用例应当包括输入数据与预期输出两个要素。黑盒测试关注程序的功能表现，不关心内部实现；白盒测试关注程序内部逻辑结构的覆盖程度。",
    "测试级别分为单元测试、集成测试、确认测试与系统测试：单元测试针对模块，集成测试考察模块之间的接口，确认测试对照需求验证功能，系统测试在完整运行环境下进行。回归测试用于验证修改没有引入新的问题。",
    "测试用例设计常用等价类划分、边界值分析、判定表与场景法。缺陷管理需要记录缺陷编号、复现步骤、严重程度、责任人与修复版本，并在修复后执行回归测试，确认缺陷关闭且没有引入新问题。",
]

D11_PARAS = [
    "线性表是具有相同特性的数据元素的有限序列，是最基本、最常用的数据结构之一。线性表中除第一个元素外，每个元素有且仅有一个直接前驱；除最后一个元素外，每个元素有且仅有一个直接后继。",
    "顺序存储用一段连续的存储单元依次存放表中的元素，逻辑上相邻的元素在物理位置上也相邻。顺序表支持按位随机访问，存取第 i 个元素的时间为常量；但插入与删除需要平均移动表中约一半的元素。",
    "链式存储通过指针把一系列存储结点链接起来，结点之间在物理位置上可以不相邻。单链表的插入与删除只需要修改相关结点的指针，不需要移动元素；但访问第 i 个元素必须从头结点开始顺序遍历。",
    "单链表的基本操作包括头插法建表、尾插法建表、按序号查找、按值查找、插入结点与删除结点。实现这些操作时需要特别注意头结点、尾结点与空表等边界条件的处理。",
    "循环链表把表中最后一个结点的指针指向头结点，使得从表中任一结点出发都能访问整个链表；双向链表为每个结点增加指向前驱的指针，使得查找前驱的操作更为高效。",
]


def _hash_password(raw: str) -> str:
    return bcrypt.hashpw(raw.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")


def _text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _embedding(text: str, dim: int = 64) -> list[float]:
    """确定性占位向量：仅用于种子 Chroma，真实链路替换为 Embedding API。"""
    raw = hashlib.sha256(text.encode("utf-8")).digest()
    values: list[float] = []
    while len(values) < dim:
        for b in raw:
            values.append((b / 255.0) * 2.0 - 1.0)
            if len(values) >= dim:
                break
        raw = hashlib.sha256(raw).digest()
    norm = math.sqrt(sum(v * v for v in values)) or 1.0
    return [round(v / norm, 6) for v in values]


def _reset_local_storage() -> None:
    if not DATABASE_URL.startswith("sqlite"):
        raise SystemExit("seed.py 仅支持 sqlite:// 开发数据库；部署库请使用迁移/初始化脚本。")
    engine.dispose()
    db_path = DATA_DIR / "app.db"
    for suffix in ("", "-wal", "-shm"):
        p = Path(str(db_path) + suffix)
        if p.exists():
            p.unlink()
    shutil.rmtree(CHROMA_DIR, ignore_errors=True)
    CHROMA_DIR.mkdir(parents=True, exist_ok=True)


def seed_database() -> dict[str, int]:
    _reset_local_storage()

    from app.db import init_db

    init_db()
    now = datetime.now().replace(microsecond=0)
    quota_date = date.today()

    with SessionLocal() as db:
        # 1) users：1 管理员 + 2 教师 + 4 学生 = 7
        users = [
            User(account="Y0001", password_hash=_hash_password(SEED_PASSWORD), display_name="赵工", role="sysadmin", status="active", quota_date=quota_date, quota_used=0, credit_score=100),
            User(account="T7001", password_hash=_hash_password(SEED_PASSWORD), display_name="陈老师", role="teacher", status="active", quota_date=quota_date, quota_used=0, credit_score=100),
            User(account="T7002", password_hash=_hash_password(SEED_PASSWORD), display_name="刘老师", role="teacher", status="active", quota_date=quota_date, quota_used=0, credit_score=100),
            User(account="S2023001", password_hash=_hash_password(SEED_PASSWORD), display_name="张小明", role="student", status="active", quota_date=quota_date, quota_used=0, credit_score=100),
            User(account="S2023002", password_hash=_hash_password(SEED_PASSWORD), display_name="李华", role="student", status="active", quota_date=quota_date, quota_used=0, credit_score=55),
            User(account="S2023003", password_hash=_hash_password(SEED_PASSWORD), display_name="王芳", role="student", status="active", quota_date=quota_date, quota_used=0, credit_score=100),
            User(account="S2023005", password_hash=_hash_password(SEED_PASSWORD), display_name="赵敏", role="student", status="active", quota_date=quota_date, quota_used=0, credit_score=82),
        ]
        db.add_all(users)
        db.flush()
        user_id = {u.account: u.id for u in users}

        # 2) courses：C001/C002
        courses = [
            Course(code="C001", name="软件工程", term="2026-2027-1", visibility="enrolled", status="active"),
            Course(code="C002", name="数据结构", term="2026-2027-1", visibility="enrolled", status="active"),
        ]
        db.add_all(courses)
        db.flush()
        course_id = {c.code: c.id for c in courses}

        # 3) course_members：5 条 C001 + 2 条 C002
        members = [
            CourseMember(course_id=course_id["C001"], user_id=user_id["T7001"], relation="teacher"),
            CourseMember(course_id=course_id["C002"], user_id=user_id["T7002"], relation="teacher"),
            CourseMember(course_id=course_id["C001"], user_id=user_id["S2023001"], relation="student"),
            CourseMember(course_id=course_id["C001"], user_id=user_id["S2023002"], relation="student"),
            CourseMember(course_id=course_id["C001"], user_id=user_id["S2023003"], relation="student"),
            CourseMember(course_id=course_id["C001"], user_id=user_id["S2023005"], relation="student"),
            CourseMember(course_id=course_id["C002"], user_id=user_id["S2023001"], relation="student"),
        ]
        db.add_all(members)

        # 4) documents：7 份
        doc_specs = [
            ("D-01", "C001", "软件工程-第3章-需求分析", "课件", "第 3 章", DOC_STATUS["PUBLISHED"], "T7001", D1_PARAS, None, None),
            ("D-02", "C001", "需求规格说明书写作模板", "讲义", "附录 A", DOC_STATUS["PUBLISHED"], "T7001", D2_PARAS, None, None),
            ("D-03", "C001", "软件工程-第4章-总体设计", "课件", "第 4 章", DOC_STATUS["PENDING_REVIEW"], "T7001", D3_PARAS, None, None),
            ("D-04", "C001", "软件工程-习题集-需求分析", "习题", "第 3 章习题", DOC_STATUS["PROCESS_FAILED"], "T7001", D4_PARAS, "parsing", "文档解析异常：示例文件损坏"),
            ("D-05", "C001", "软件工程-旧版讲义-需求分析(2024)", "讲义", "第 3 章", DOC_STATUS["OFFLINE"], "T7001", D5_PARAS, None, None),
            ("D-06", "C001", "软件工程-第5章-软件测试", "课件", "第 5 章", DOC_STATUS["PROCESS_FAILED"], "T7001", D6_PARAS, "embedding", "IF-02 向量化调用失败"),
            ("D-11", "C002", "数据结构-第2章-线性表", "课件", "第 2 章", DOC_STATUS["PUBLISHED"], "T7002", D11_PARAS, None, None),
        ]
        docs: dict[str, Document] = {}
        for doc_id, course_code, title, doc_type, chapter, status, teacher, paras, failure_stage, error in doc_specs:
            text = "\n\n".join(paras)
            doc = Document(
                id=int(doc_id.split("-")[1]) if doc_id.split("-")[1].isdigit() else None,
                course_id=course_id[course_code],
                title=title,
                doc_type=doc_type,
                chapter=chapter,
                version=1,
                status=status,
                processing_stage=None,
                failure_stage=failure_stage,
                error_message=error,
                processing_started_at=now if status == DOC_STATUS["PROCESS_FAILED"] else None,
                processing_finished_at=now if status != DOC_STATUS["PROCESS_FAILED"] else None,
                storage_path=f"storage/documents/{doc_id}/source.md",
                text_hash=_text_hash(text),
                uploaded_by=user_id[teacher],
                reviewed_by=user_id[teacher] if status in (DOC_STATUS["PUBLISHED"], DOC_STATUS["OFFLINE"]) else None,
                reviewed_at=now if status in (DOC_STATUS["PUBLISHED"], DOC_STATUS["OFFLINE"]) else None,
                reject_note=None,
                offline_reason="内容与最新教材不一致，已由新版讲义替代" if doc_id == "D-05" else None,
                pending_since=now if status == DOC_STATUS["PENDING_REVIEW"] else None,
            )
            # Document.id 用显式数字，保持与原型 D-01..D-11 的编号一致
            doc.id = int(doc_id.replace("D-", ""))
            db.add(doc)
            docs[doc_id] = doc
        db.flush()

        # 5) chunks：22 个
        chunk_specs: list[tuple[str, str, list[str]]] = [
            ("D-01", "C01", D1_PARAS),
            ("D-02", "C02", D2_PARAS),
            ("D-03", "C03", D3_PARAS),
            ("D-05", "C05", D5_PARAS),
            ("D-06", "C06", D6_PARAS),
            ("D-11", "C11", D11_PARAS),
        ]
        chunks: list[Chunk] = []
        for doc_id, prefix, paras in chunk_specs:
            doc = docs[doc_id]
            for idx, text in enumerate(paras, start=1):
                chunk = Chunk(
                    id=f"{prefix}-S{idx:02d}",
                    doc_id=doc.id,
                    seq=idx,
                    chapter=doc.chapter,
                    loc=f"切片 {idx}/{len(paras)}",
                    text=text,
                    text_len=len(text),
                    version=1,
                    vector_ref=f"chunk:{prefix}-S{idx:02d}",
                )
                db.add(chunk)
                chunks.append(chunk)
        db.flush()

        # 6) FAQs：2 条
        faqs = [
            Faq(course_id=course_id["C001"], question="作业提交格式是什么？", answer="本课程作业以 PDF 格式提交至课程平台，命名格式为：学号-姓名-作业编号.pdf（课程问答集）。", keywords=["作业", "格式"], enabled=True, created_by=user_id["T7001"]),
            Faq(course_id=course_id["C001"], question="考试范围包括哪些章节？", answer="考试范围以课程公告与最后一节课的复习说明为准；重点覆盖需求分析、总体设计、详细设计与软件测试章节（课程问答集）。", keywords=["考试", "范围"], enabled=True, created_by=user_id["T7001"]),
        ]
        db.add_all(faqs)

        # 7) system_params
        for code, spec in DEFAULT_PARAMS.items():
            db.add(
                SystemParam(
                    code=code,
                    value_json=spec["value"],
                    value_type=spec["type"],
                    status=spec["status"],
                    updated_by=user_id["Y0001"],
                )
            )

        # 8) 审计种子
        db.add(
            AuditLog(
                actor_id=user_id["Y0001"],
                actor_role="sysadmin",
                action="seed_init",
                target_type="system",
                target_id="seed",
                before_json=None,
                after_json={"users": len(users), "courses": len(courses), "documents": len(docs), "chunks": len(chunks), "faqs": len(faqs)},
                ip="127.0.0.1",
            )
        )

        db.commit()

    return {
        "users": len(users),
        "courses": len(courses),
        "course_members": len(members),
        "documents": len(docs),
        "chunks": len(chunks),
        "faqs": len(faqs),
        "params": len(DEFAULT_PARAMS),
        "audit_logs": 1,
    }


def seed_chroma() -> int:
    client = chromadb.PersistentClient(path=str(CHROMA_DIR))
    try:
        client.delete_collection(CHROMA_COLLECTION)
    except Exception:
        pass
    collection = client.get_or_create_collection(
        name=CHROMA_COLLECTION,
        metadata={"hnsw:space": "cosine"},
    )

    rows: list[tuple[str, str, str, dict]] = []
    with SessionLocal() as db:
        for doc in db.query(Document).all():
            doc_status = doc.status
            course = db.get(Course, doc.course_id)
            course_code = course.code if course else str(doc.course_id)
            for chunk in db.query(Chunk).filter(Chunk.doc_id == doc.id).order_by(Chunk.seq).all():
                rows.append(
                    (
                        f"chunk:{chunk.id}",
                        chunk.text,
                        course_code,
                        {
                            "course_id": course_code,
                            "doc_id": doc.id,
                            "chunk_id": chunk.id,
                            "status": doc_status,
                            "doc_title": doc.title,
                            "chapter": chunk.chapter,
                            "loc": chunk.loc,
                        },
                    )
                )

    if rows:
        collection.upsert(
            ids=[r[0] for r in rows],
            documents=[r[1] for r in rows],
            metadatas=[r[3] for r in rows],
            embeddings=[_embedding(r[1]) for r in rows],
        )
    return collection.count()


def main() -> None:
    counts = seed_database()
    chroma_count = seed_chroma()
    print("Seed completed")
    for key, value in counts.items():
        print(f"{key}={value}")
    print(f"chroma_chunks={chroma_count}")
    print(f"demo_password={SEED_PASSWORD}")
    print(f"database={DATABASE_URL}")
    print(f"chroma_path={CHROMA_DIR}")


if __name__ == "__main__":
    main()
