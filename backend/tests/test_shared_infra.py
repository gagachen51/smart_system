"""共享基础设施冒烟测试：ports、embedding 回退、CORS、11 张表。"""

from __future__ import annotations

from fastapi.testclient import TestClient

from app.integrations.embedding import EMBEDDING_DIM, get_embedding_vector, has_real_llm_key
from app.main import app
from app.models import Base
from app.services.ports import (
    NullAuditAdapter,
    NullNotificationAdapter,
    NullRetrievalIndexAdapter,
)


def test_eleven_core_tables_registered() -> None:
    assert len(Base.metadata.tables) == 11
    assert {
        "users",
        "courses",
        "course_members",
        "documents",
        "chunks",
        "qa_records",
        "qa_citations",
        "corrections",
        "faqs",
        "system_params",
        "audit_logs",
    } == set(Base.metadata.tables)


def test_null_ports_are_safe() -> None:
    retrieval = NullRetrievalIndexAdapter()
    retrieval.upsert_document(1)
    retrieval.delete_document(1)
    retrieval.invalidate_bm25(1)

    notification = NullNotificationAdapter()
    notification.notify_offline(1, "test")
    notification.notify_correction(1, "test")

    audit = NullAuditAdapter()
    audit.write(None, 1, "teacher", "test", "document", "1", None, None, "127.0.0.1")


def test_embedding_fallback_without_key(monkeypatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "your_api_key_here")
    assert not has_real_llm_key()
    first = get_embedding_vector("数据流图")
    second = get_embedding_vector("数据流图")
    assert len(first) == EMBEDDING_DIM
    assert first == second
    assert any(v != 0 for v in first)


def test_embedding_force_local(monkeypatch) -> None:
    monkeypatch.setenv("LLM_API_KEY", "sk-real-looking-key")
    assert has_real_llm_key()
    vector = get_embedding_vector("数据流图", force_local=True)
    assert len(vector) == EMBEDDING_DIM


def test_cors_allows_web_8080() -> None:
    client = TestClient(app)
    origin = "http://127.0.0.1:8080"
    response = client.get("/api/v1/health", headers={"Origin": origin})
    assert response.status_code == 200
    assert response.headers.get("access-control-allow-origin") == origin
    assert response.headers.get("access-control-allow-credentials") == "true"
