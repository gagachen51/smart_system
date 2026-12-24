"""Course content, retrieval and question answering domain objects.

新增模块（阶段 4）：不改动 ``models.py`` 既有的课程可见性对象，只在此补充
资料、切片、问答记录与账号/成员管理所需的领域对象。
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

FMT = "%Y-%m-%d %H:%M:%S"


def fmt_ts(value: datetime) -> str:
    return value.strftime(FMT)


def parse_ts(value: str | None) -> datetime | None:
    return datetime.strptime(value, FMT) if value else None


def parse_ts_required(value: str) -> datetime:
    parsed = parse_ts(value)
    return parsed if parsed is not None else datetime.min


class DocumentStatus(StrEnum):
    """资料状态机（ST-02）。

    uploaded -> processing -> pending_review -> published | rejected
    process_failed --(retry)--> pending_review
    published --(offline)--> offline
    """

    UPLOADED = "uploaded"
    PROCESSING = "processing"
    PENDING_REVIEW = "pending_review"
    PUBLISHED = "published"
    REJECTED = "rejected"
    PROCESS_FAILED = "process_failed"
    OFFLINE = "offline"


@dataclass(frozen=True, slots=True)
class Document:
    id: int
    course_id: int
    title: str
    doc_type: str
    status: DocumentStatus
    content: str
    char_count: int
    uploader_id: str
    reason: str
    retention_until: datetime
    created_at: datetime
    updated_at: datetime
    published_at: datetime | None = None
    file_name: str = ""
    mime: str = ""
    file_size: int = 0


@dataclass(frozen=True, slots=True)
class Chunk:
    id: int
    document_id: int
    seq: int
    text: str
    char_count: int


@dataclass(frozen=True, slots=True)
class ManagedAccount:
    """账号视图：内核账号 + 应用角色档案。"""

    account_id: str
    role: str
    display_name: str
    status: str
    must_change_password: bool
    created_at: datetime


@dataclass(frozen=True, slots=True)
class MemberRow:
    """课程成员视图（含账号角色与状态）。"""

    account_id: str
    relation: str
    display_name: str
    role: str
    status: str


@dataclass(frozen=True, slots=True)
class QaRecord:
    id: int
    course_id: int
    account_id: str
    question: str
    answer: str
    refused: bool
    score: float
    created_at: datetime


@dataclass(frozen=True, slots=True)
class QaCitationRecord:
    id: int
    qa_id: int
    chunk_id: int
    document_id: int
    document_title: str
    snippet: str
    score: float
    rank: int
