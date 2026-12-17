"""阶段 4：检索与问答 API 测试（只用已发布资料、结果上限、拒答阈值与引用）。"""

from __future__ import annotations

from smart_system.app.domain import rules
from tests.helpers import PASSWORD, login

DOC_A_CONTENT = (
    "软件需求分析是需求工程的核心环节。\n\n"
    "需求规格说明书需要描述功能需求和非功能需求。\n\n"
    "软件测试用例设计遵循覆盖原则。"
)
DOC_B_CONTENT = "数据库索引可以加速查询。"
CITATION_FIELDS = {"chunk_id", "document_id", "document_title", "snippet", "score"}


def _prepare(client, ctx):
    for account_id, role in (("t1", "teacher"), ("s1", "student"), ("s2", "student")):
        ctx.create_account(account_id, PASSWORD, role=role, display_name=account_id)
    admin_headers = login(client, "admin1")
    created = client.post(
        "/api/courses",
        headers=admin_headers,
        json={"code": "QA101", "name": "问答课", "term": "2026 春", "visibility": "enrolled"},
    )
    assert created.status_code == 201, created.text
    course_id = created.json()["data"]["id"]
    for account_id, relation in (("t1", "teacher"), ("s1", "student")):
        response = client.post(
            f"/api/courses/{course_id}/members",
            headers=admin_headers,
            json={"account_id": account_id, "relation": relation},
        )
        assert response.status_code == 201, response.text

    teacher = login(client, "t1")
    doc_a = client.post(
        f"/api/courses/{course_id}/documents",
        headers=teacher,
        json={"title": "软件工程讲义", "doc_type": "md", "content": DOC_A_CONTENT},
    )
    assert doc_a.status_code == 201, doc_a.text
    doc_a_id = doc_a.json()["data"]["id"]
    approved = client.post(
        f"/api/documents/{doc_a_id}/review", headers=teacher, json={"decision": "approve"}
    )
    assert approved.status_code == 200, approved.text
    doc_b = client.post(
        f"/api/courses/{course_id}/documents",
        headers=teacher,
        json={"title": "待审资料", "doc_type": "md", "content": DOC_B_CONTENT},
    )
    assert doc_b.status_code == 201, doc_b.text
    return {"course_id": course_id, "doc_a": doc_a_id, "doc_b": doc_b.json()["data"]["id"]}


def test_search_only_uses_published_chunks_and_clamps_top_k(client, ctx, admin):
    info = _prepare(client, ctx)
    headers = login(client, "s1")
    url = f"/api/courses/{info['course_id']}/search"

    response = client.get(url, headers=headers, params={"q": "软件需求分析"})
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    hits = data["hits"]
    assert hits, "expected ranked hits from the published document"
    assert data["top_k"] == rules.TOP_K_DEFAULT
    assert {hit["document_id"] for hit in hits} == {info["doc_a"]}
    assert all(set(hit) == CITATION_FIELDS for hit in hits)
    scores = [hit["score"] for hit in hits]
    assert scores == sorted(scores, reverse=True)

    # 只有待审资料包含的关键词不会命中（未发布资料不参与检索）
    pending_only = client.get(url, headers=headers, params={"q": "数据库索引"})
    assert pending_only.status_code == 200
    assert pending_only.json()["data"]["hits"] == []

    limited = client.get(url, headers=headers, params={"q": "需求", "top_k": 2})
    assert limited.status_code == 200
    assert limited.json()["data"]["top_k"] == 2
    assert len(limited.json()["data"]["hits"]) <= 2

    for params in (
        {"q": "需求", "top_k": 0},
        {"q": "需求", "top_k": 21},
        {"q": "x" * 201},
        {},
    ):
        assert client.get(url, headers=headers, params=params).status_code == 422
    assert client.get(url, headers=headers, params={"q": "   "}).status_code == 422


def test_search_ask_and_history_require_visible_course(client, ctx, admin):
    info = _prepare(client, ctx)
    course_id = info["course_id"]
    outsider = login(client, "s2")

    search = client.get(f"/api/courses/{course_id}/search", headers=outsider, params={"q": "需求"})
    assert search.status_code == 403
    assert search.json()["error"]["rule"] == "BR-11"
    ask = client.post(
        f"/api/courses/{course_id}/qa", headers=outsider, json={"question": "需求分析"}
    )
    assert ask.status_code == 403
    assert client.get(f"/api/courses/{course_id}/qa/history", headers=outsider).status_code == 403

    client.cookies.clear()
    anonymous = client.get(f"/api/courses/{course_id}/search", params={"q": "需求"})
    assert anonymous.status_code == 401
    assert anonymous.json()["error"]["code"] == "UNAUTHENTICATED"

    member = login(client, "s1")
    allowed = client.post(
        f"/api/courses/{course_id}/qa", headers=member, json={"question": "什么是软件需求分析？"}
    )
    assert allowed.status_code == 200, allowed.text


def test_qa_answer_carries_citations_and_history(client, ctx, admin):
    info = _prepare(client, ctx)
    course_id = info["course_id"]
    headers = login(client, "s1")
    url = f"/api/courses/{course_id}/qa"

    first = client.post(url, headers=headers, json={"question": "什么是软件需求分析？"})
    assert first.status_code == 200, first.text
    answer = first.json()["data"]
    assert answer["refused"] is False
    assert "软件工程讲义" in answer["answer"]
    assert answer["score"] >= rules.REFUSAL_THRESHOLD
    assert 1 <= len(answer["citations"]) <= rules.CITATION_LIMIT
    assert all(set(item) == CITATION_FIELDS for item in answer["citations"])
    assert answer["citations"][0]["document_id"] == info["doc_a"]
    assert answer["citations"][0]["snippet"]
    assert answer["created_at"]

    history = client.get(f"/api/courses/{course_id}/qa/history", headers=headers)
    assert history.status_code == 200
    records = history.json()["data"]["records"]
    assert [record["id"] for record in records] == [answer["id"]]
    assert records[0]["question"] == answer["question"]
    assert records[0]["citations"] == answer["citations"]

    second = client.post(url, headers=headers, json={"question": "需求规格说明书需要描述什么？"})
    assert second.status_code == 200, second.text
    assert second.json()["data"]["refused"] is False
    history_again = client.get(f"/api/courses/{course_id}/qa/history", headers=headers).json()["data"]["records"]
    assert len(history_again) == 2
    assert history_again[0]["id"] == second.json()["data"]["id"]

    with ctx.db.read() as conn:
        assert conn.execute("SELECT COUNT(*) AS c FROM qa_records").fetchone()["c"] == 2
        assert conn.execute("SELECT COUNT(*) AS c FROM qa_citations").fetchone()["c"] >= 1
        assert conn.execute("SELECT COUNT(*) AS c FROM audit_logs WHERE action = 'qa.ask'").fetchone()["c"] == 2


def test_qa_refuses_when_no_published_evidence(client, ctx, admin):
    info = _prepare(client, ctx)
    course_id = info["course_id"]
    headers = login(client, "s1")
    url = f"/api/courses/{course_id}/qa"

    refused = client.post(url, headers=headers, json={"question": "量子纠缠的贝尔不等式是什么？"})
    assert refused.status_code == 200, refused.text
    data = refused.json()["data"]
    assert data["refused"] is True
    assert data["answer"] == rules.REFUSAL_MESSAGE
    assert data["citations"] == []
    assert data["score"] < rules.REFUSAL_THRESHOLD

    # 只有待审资料包含的内容同样拒答：未发布资料不能作为引用来源。
    pending = client.post(url, headers=headers, json={"question": "数据库索引怎么加速查询？"})
    assert pending.status_code == 200
    assert pending.json()["data"]["refused"] is True
    assert pending.json()["data"]["citations"] == []

    with ctx.db.read() as conn:
        rows = conn.execute("SELECT refused FROM qa_records ORDER BY id").fetchall()
        assert [bool(row["refused"]) for row in rows] == [True, True]
        assert conn.execute("SELECT COUNT(*) AS c FROM qa_citations").fetchone()["c"] == 0


def test_offline_document_is_excluded_from_retrieval(client, ctx, admin):
    info = _prepare(client, ctx)
    course_id = info["course_id"]
    teacher = login(client, "t1")
    offlined = client.post(
        f"/api/documents/{info['doc_a']}/offline", headers=teacher, json={"reason": "已过时"}
    )
    assert offlined.status_code == 200, offlined.text

    headers = login(client, "s1")
    search = client.get(f"/api/courses/{course_id}/search", headers=headers, params={"q": "软件需求分析"})
    assert search.status_code == 200
    assert search.json()["data"]["hits"] == []
    answer = client.post(
        f"/api/courses/{course_id}/qa", headers=headers, json={"question": "什么是软件需求分析？"}
    )
    assert answer.status_code == 200
    assert answer.json()["data"]["refused"] is True
    assert answer.json()["data"]["citations"] == []


def test_ask_and_history_validation(client, ctx, admin):
    info = _prepare(client, ctx)
    course_id = info["course_id"]
    headers = login(client, "s1")
    url = f"/api/courses/{course_id}/qa"

    assert client.post(url, headers=headers, json={"question": ""}).status_code == 422
    assert client.post(url, headers=headers, json={"question": "x" * 501}).status_code == 422
    assert client.post(url, headers=headers, json={"question": "   "}).status_code == 422
    assert client.post(url, headers=headers, json={"question": "需求", "extra": 1}).status_code == 422
    assert client.post("/api/courses/9999/qa", headers=headers, json={"question": "需求"}).status_code == 404

    history = f"/api/courses/{course_id}/qa/history"
    assert client.get(history, headers=headers, params={"limit": 0}).status_code == 422
    assert client.get(history, headers=headers, params={"limit": 51}).status_code == 422
    assert client.get(history, headers=headers).json()["data"] == {"records": []}
