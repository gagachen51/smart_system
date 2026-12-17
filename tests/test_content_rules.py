from smart_system.app.domain import rules
from smart_system.app.domain.content import DocumentStatus
from smart_system.app.domain.models import Role


def test_manage_course_rule_matrix():
    assert rules.can_manage_course(Role.ADMIN, False) is True
    assert rules.can_manage_course(Role.ADMIN, True) is True
    assert rules.can_manage_course(Role.TEACHER, True) is True
    assert rules.can_manage_course(Role.TEACHER, False) is False
    assert rules.can_manage_course(Role.STUDENT, True) is False


def test_document_read_rule():
    assert rules.can_read_document(DocumentStatus.PUBLISHED, False) is True
    for status in DocumentStatus:
        assert rules.can_read_document(status, True) is True
    for status in (
        DocumentStatus.UPLOADED,
        DocumentStatus.PROCESSING,
        DocumentStatus.PENDING_REVIEW,
        DocumentStatus.REJECTED,
        DocumentStatus.PROCESS_FAILED,
        DocumentStatus.OFFLINE,
    ):
        assert rules.can_read_document(status, False) is False


def test_document_upload_validation():
    assert rules.document_upload_error(title="需求分析", doc_type="md", content="正文") is None
    assert rules.document_upload_error(title="  ", doc_type="md", content="正文") is not None
    assert (
        rules.document_upload_error(title="x" * (rules.MAX_TITLE_CHARS + 1), doc_type="md", content="正文")
        is not None
    )
    assert rules.document_upload_error(title="t", doc_type="pdf", content="正文") is not None
    assert rules.document_upload_error(title="t", doc_type="md", content="") is not None
    assert (
        rules.document_upload_error(
            title="t", doc_type="md", content="x" * (rules.MAX_DOCUMENT_CHARS + 1)
        )
        is not None
    )


def test_membership_relation_matches_role():
    assert rules.membership_error("student", Role.STUDENT) is None
    assert rules.membership_error("teacher", Role.TEACHER) is None
    assert rules.membership_error("student", Role.TEACHER) is not None
    assert rules.membership_error("teacher", Role.STUDENT) is not None
    assert rules.membership_error("student", Role.ADMIN) is not None
    assert rules.membership_error("assistant", Role.STUDENT) is not None


def test_document_state_machine_transitions():
    assert rules.document_action_error(DocumentStatus.PENDING_REVIEW, "approve") is None
    assert rules.document_action_error(DocumentStatus.PENDING_REVIEW, "reject") is None
    assert rules.document_action_error(DocumentStatus.PUBLISHED, "offline") is None
    assert rules.document_action_error(DocumentStatus.PROCESS_FAILED, "retry") is None
    assert rules.document_action_error(DocumentStatus.PENDING_REVIEW, "offline") is not None
    assert rules.document_action_error(DocumentStatus.PUBLISHED, "approve") is not None
    assert rules.document_action_error(DocumentStatus.OFFLINE, "offline") is not None
    assert rules.document_action_error(DocumentStatus.REJECTED, "retry") is not None
    assert rules.document_action_error(DocumentStatus.PENDING_REVIEW, "publish") is not None


def test_chunk_text_splits_paragraphs_and_caps_size():
    assert rules.chunk_text("   ") == []
    assert rules.chunk_text("第一段\n\n第二段") == ["第一段", "第二段"]
    long_text = "字" * (rules.CHUNK_CHARS * 2 + 5)
    parts = rules.chunk_text(long_text)
    assert len(parts) == 3
    assert all(len(part) <= rules.CHUNK_CHARS for part in parts)
    assert "".join(parts) == long_text


def test_effective_top_k_clamps():
    assert rules.effective_top_k(None) == rules.TOP_K_DEFAULT
    assert rules.effective_top_k(0) == 1
    assert rules.effective_top_k(1000) == rules.TOP_K_MAX
    assert rules.effective_top_k(7) == 7


def test_search_candidates_and_refusal_threshold():
    candidates = [
        (1, 10, "软件工程", "软件需求分析包括功能需求和非功能需求。"),
        (2, 10, "软件工程", "数据库索引用于加速查询。"),
        (3, 11, "数据结构", "线性表是最基础的数据结构。"),
    ]
    hits = rules.search_candidates("软件需求分析", candidates, 5)
    assert hits, "expected at least one hit"
    assert hits[0][0] == 1
    assert hits[0][4] >= rules.REFUSAL_THRESHOLD

    answer, refused = rules.build_answer(hits)
    assert refused is False
    assert "软件工程" in answer
    assert rules.REFUSAL_MESSAGE not in answer

    assert rules.search_candidates("量子力学的波函数", candidates, 5) == []
    answer, refused = rules.build_answer([])
    assert refused is True
    assert answer == rules.REFUSAL_MESSAGE

    # 多词查询只命中少部分词时仍拒答（覆盖率低于阈值）。
    partial = rules.search_candidates("软件 数据库 量子 相对论 波函数 线性表", candidates, 5)
    assert partial
    assert partial[0][4] < rules.REFUSAL_THRESHOLD
    assert rules.build_answer(partial)[1] is True
