"""Pure access rules for the course catalog."""

import re
from typing import Sequence

from .content import DocumentStatus
from .models import Role, Visibility


def can_view_course(role: Role, visibility: Visibility, is_member: bool) -> bool:
    """BR-11 and PR-02: course content requires membership (admins see all).

    ``visibility`` only controls discoverability/joining: a public course can be joined
    without an invite code, but reading its materials and assignments still requires
    course membership. Membership must match the account's role.
    """
    if role == Role.ADMIN:
        return True
    return bool(is_member)


def can_discover_course(role: Role, visibility: Visibility, is_member: bool) -> bool:
    """Courses that may appear in the course library for browsing/joining."""

    if can_view_course(role, visibility, is_member):
        return True
    return role == Role.STUDENT and visibility == Visibility.PUBLIC


# ---------------------------------------------------------------------------
# 阶段 4：账号/课程管理、课程资料与检索问答的纯规则
# ---------------------------------------------------------------------------

# 资料与问答的参数基线（写入 SRS 后视为已冻结；修改需同步 SRS/API 契约/测试）
ALLOWED_DOC_TYPES = frozenset({"md", "txt"})
MAX_TITLE_CHARS = 120
MAX_DOCUMENT_CHARS = 100_000
CHUNK_CHARS = 600
RETENTION_DAYS = 180
TOP_K_DEFAULT = 5
TOP_K_MAX = 20
MAX_QUERY_CHARS = 200
MAX_QUESTION_CHARS = 500
CITATION_LIMIT = 3
REFUSAL_THRESHOLD = 0.34
ROSTER_MAX_ENTRIES = 200
REFUSAL_MESSAGE = "未在当前课程已发布资料中找到足够依据，请更换关键词或联系任课教师。"
SNIPPET_CHARS = 120

# ---------------------------------------------------------------------------
# Phase 0 参数口径（system_params 白名单，与 app/storage/migrations.py app v3 一致）
# 读取口径：优先读取 system_params 当前值，并按“发起请求时快照”使用；缺失/非法时
# 回退本文件常量。修改参数只影响之后的新请求/新语料，不回溯已有问答记录。
# 默认 sim_threshold 必须保持 REFUSAL_THRESHOLD(0.34)，避免破坏现有 59 条测试。
# ---------------------------------------------------------------------------
PARAM_SIM_THRESHOLD = "sim_threshold"
PARAM_TOP_K = "top_k"
PARAM_DAILY_QUOTA = "daily_quota"
PARAM_QUESTION_MAX_LEN = "question_max_len"
PARAM_HYBRID_VECTOR_WEIGHT = "hybrid_vector_weight"
PARAM_HYBRID_BM25_WEIGHT = "hybrid_bm25_weight"
PARAM_CORRECTION_WINDOW_DAYS = "correction_window_days"
PARAM_CHUNK_SIZE = "chunk_size"
PARAM_CHUNK_MIN = "chunk_min"
PARAM_CHUNK_OVERLAP = "chunk_overlap"

PARAM_DEFAULTS: dict[str, str] = {
    PARAM_SIM_THRESHOLD: str(REFUSAL_THRESHOLD),
    PARAM_TOP_K: str(TOP_K_DEFAULT),
    PARAM_DAILY_QUOTA: "20",
    PARAM_QUESTION_MAX_LEN: str(MAX_QUESTION_CHARS),
    PARAM_HYBRID_VECTOR_WEIGHT: "0.6",
    PARAM_HYBRID_BM25_WEIGHT: "0.4",
    PARAM_CORRECTION_WINDOW_DAYS: "7",
    PARAM_CHUNK_SIZE: str(CHUNK_CHARS),
    PARAM_CHUNK_MIN: "50",
    PARAM_CHUNK_OVERLAP: "50",
}


def can_manage_course(role: Role, is_course_teacher: bool) -> bool:
    """PR-04/PR-05: administrators manage every course; teachers only their own."""
    if role == Role.ADMIN:
        return True
    return role == Role.TEACHER and is_course_teacher


def can_read_document(status: DocumentStatus, is_manager: bool) -> bool:
    """BR-13: only published documents are readable by non-managers."""
    if is_manager:
        return True
    return status == DocumentStatus.PUBLISHED


def document_upload_error(*, title: str, doc_type: str, content: str) -> str | None:
    """Return a validation message for a document upload, or ``None``."""

    cleaned_title = (title or "").strip()
    if not cleaned_title:
        return "Document title must not be empty"
    if len(cleaned_title) > MAX_TITLE_CHARS:
        return f"Document title must be at most {MAX_TITLE_CHARS} characters"
    if doc_type not in ALLOWED_DOC_TYPES:
        return "Document type must be one of: " + ", ".join(sorted(ALLOWED_DOC_TYPES))
    if not content:
        return "Document content must not be empty"
    if len(content) > MAX_DOCUMENT_CHARS:
        return f"Document content must be at most {MAX_DOCUMENT_CHARS} characters"
    return None


def membership_error(relation: str, account_role: Role) -> str | None:
    """BR-12: member relation must match the account's business role."""

    if relation not in {"student", "teacher"}:
        return "Course relation must be student or teacher"
    expected = Role.STUDENT if relation == "student" else Role.TEACHER
    if account_role != expected:
        return f"A {relation} course relation requires a {relation} account role"
    return None


_DOCUMENT_ACTIONS: dict[str, frozenset[DocumentStatus]] = {
    "retry": frozenset({DocumentStatus.PROCESS_FAILED}),
    "approve": frozenset({DocumentStatus.PENDING_REVIEW}),
    "reject": frozenset({DocumentStatus.PENDING_REVIEW}),
    "offline": frozenset({DocumentStatus.PUBLISHED}),
}


def document_action_error(current: DocumentStatus, action: str) -> str | None:
    """ST-02: return a message when ``action`` is not allowed in ``current``."""

    allowed = _DOCUMENT_ACTIONS.get(action)
    if allowed is None:
        return f"Unknown document action: {action}"
    if current not in allowed:
        return f"Document in status {current} cannot {action}"
    return None


def chunk_text(content: str, *, max_chars: int = CHUNK_CHARS) -> list[str]:
    """Split content by blank lines and cap each chunk at ``max_chars``."""

    normalized = (content or "").replace("\r\n", "\n").replace("\r", "\n")
    chunks: list[str] = []
    for block in re.split(r"\n\s*\n", normalized):
        text = block.strip()
        while len(text) > max_chars:
            head = text[:max_chars].strip()
            if head:
                chunks.append(head)
            text = text[max_chars:].strip()
        if text:
            chunks.append(text)
    return chunks


_TOKEN_PATTERN = re.compile(r"[a-z0-9]+|[\u4e00-\u9fff]+")


def query_terms(text: str) -> list[str]:
    """Lowercase word tokens for Latin text; character bigrams for Chinese."""

    terms: list[str] = []
    seen: set[str] = set()
    for token in _TOKEN_PATTERN.findall((text or "").lower()):
        if token[0].isascii() or len(token) == 1:
            candidates = [token]
        else:
            candidates = [token[index : index + 2] for index in range(len(token) - 1)]
        for candidate in candidates:
            if candidate not in seen:
                seen.add(candidate)
                terms.append(candidate)
    return terms


def score_chunk(terms: Sequence[str], text: str) -> float:
    """Deterministic term coverage score in [0, 1].

    相关度 = 命中的查询词数 / 查询词总数。中文按二元切分、英文按单词切分；
    覆盖率达到 ``REFUSAL_THRESHOLD`` 才认为有依据作答（BR-15）。
    """

    if not terms:
        return 0.0
    haystack = (text or "").lower()
    matched = sum(1 for term in terms if term in haystack)
    if matched == 0:
        return 0.0
    return round(matched / len(terms), 4)


def effective_top_k(requested: int | None) -> int:
    """Clamp the caller-provided limit into the frozen range."""

    if requested is None:
        return TOP_K_DEFAULT
    return max(1, min(TOP_K_MAX, int(requested)))


def search_candidates(
    query: str,
    candidates: Sequence[tuple[int, int, str, str]],
    top_k: int,
) -> list[tuple[int, int, str, str, float]]:
    """Score ``(chunk_id, document_id, title, text)`` rows and keep the top ones.

    Ties are broken by ascending chunk id so results are deterministic.
    """

    terms = query_terms(query)
    scored: list[tuple[int, int, str, str, float]] = []
    for chunk_id, document_id, title, text in candidates:
        score = score_chunk(terms, text)
        if score > 0:
            scored.append((chunk_id, document_id, title, text, score))
    scored.sort(key=lambda item: (-item[4], item[0]))
    return scored[: max(1, int(top_k))]


def snippet_for(text: str, *, limit: int = SNIPPET_CHARS) -> str:
    flat = " ".join((text or "").split())
    if len(flat) <= limit:
        return flat
    return flat[: limit - 3].rstrip() + "..."


def build_answer(hits: Sequence[tuple[int, int, str, str, float]]) -> tuple[str, bool]:
    """BR-14/BR-15: compose an extractive answer or refuse without evidence.

    Returns ``(answer, refused)``.
    """

    if not hits or hits[0][4] < REFUSAL_THRESHOLD:
        return REFUSAL_MESSAGE, True
    parts: list[str] = []
    for _chunk_id, _document_id, title, text, _score in hits[:CITATION_LIMIT]:
        parts.append(f"《{title}》{snippet_for(text, limit=160)}")
    return "根据课程资料：" + "；".join(parts), False
