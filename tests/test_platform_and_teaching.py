"""Platform default retrieval models and teacher/student course flow tests."""

from __future__ import annotations

from tests.helpers import PASSWORD, login
from tests.test_agent_rag import FakeGateway


def test_platform_default_embedding_and_rerank_with_personal_override(client, ctx, admin):
    ctx.gateway = FakeGateway()
    admin_headers = login(client, "admin1")

    initial = client.get("/api/admin/platform-providers", headers=admin_headers)
    assert initial.status_code == 200, initial.text
    data = initial.json()["data"]
    assert data["providers"] == {"embedding": None, "rerank": None}
    assert data["presets"]["embedding"]["model"] == "BAAI/bge-m3"
    assert data["presets"]["rerank"]["model"] == "BAAI/bge-reranker-v2-m3"

    saved = client.put(
        "/api/admin/platform-providers/embedding",
        headers=admin_headers,
        json={
            "name": "平台默认向量 · BGE-M3",
            "base_url": "https://api.siliconflow.cn/v1",
            "api_key": "sk-platform-secret",
            "model": "BAAI/bge-m3",
            "provider_type": "openai_compatible",
            "enabled": True,
        },
    )
    assert saved.status_code == 200, saved.text
    embedding = saved.json()["data"]
    assert embedding["has_api_key"] is True
    assert embedding["api_key_hint"]
    assert "sk-platform-secret" not in saved.text

    saved_rerank = client.put(
        "/api/admin/platform-providers/rerank",
        headers=admin_headers,
        json={
            "name": "平台默认重排 · BGE-Reranker",
            "base_url": "https://api.siliconflow.cn/v1",
            "api_key": "sk-platform-secret",
            "model": "BAAI/bge-reranker-v2-m3",
            "provider_type": "rerank_http",
            "enabled": True,
        },
    )
    assert saved_rerank.status_code == 200, saved_rerank.text

    # Updating without a new key keeps the stored key.
    kept = client.put(
        "/api/admin/platform-providers/embedding",
        headers=admin_headers,
        json={
            "name": "平台默认向量 · BGE-M3",
            "base_url": "https://api.siliconflow.cn/v1",
            "model": "BAAI/bge-m3",
            "enabled": True,
        },
    )
    assert kept.status_code == 200, kept.text
    assert kept.json()["data"]["has_api_key"] is True

    tested = client.post(
        "/api/admin/platform-providers/embedding/test", headers=admin_headers
    )
    assert tested.status_code == 200, tested.text
    assert "latency_ms" in tested.json()["data"]

    ctx.create_account("s1", PASSWORD, role="student", display_name="学生一")
    student_headers = login(client, "s1")

    # Students need no personal embedding config when the platform default exists.
    status = client.get("/api/agent/status", headers=student_headers)
    assert status.status_code == 200, status.text
    info = status.json()["data"]
    assert info["embedding_configured"] is True
    assert info["embedding_source"] == "platform"
    assert info["rerank_configured"] is True
    assert info["rerank_source"] == "platform"
    assert info["chat_configured"] is False
    assert info["missing"] == ["chat"]

    providers = client.get("/api/settings/providers", headers=student_headers)
    payload = providers.json()["data"]
    assert payload["providers"] == []
    assert payload["platform_defaults"]["embedding"]["available"] is True
    assert payload["platform_defaults"]["embedding"]["model"] == "BAAI/bge-m3"

    # Personal embedding overrides the platform default.
    own = client.post(
        "/api/settings/providers",
        headers=student_headers,
        json={
            "name": "我的向量服务",
            "kind": "embedding",
            "base_url": "https://api.example.com/v1",
            "api_key": "sk-user-embedding",
            "model": "my-embedding-model",
        },
    )
    assert own.status_code == 201, own.text
    after = client.get("/api/agent/status", headers=student_headers).json()["data"]
    assert after["embedding_configured"] is True
    assert after["embedding_source"] == "user"

    # Non-admin accounts cannot touch platform defaults.
    denied = client.get("/api/admin/platform-providers", headers=student_headers)
    assert denied.status_code == 403
    denied_put = client.put(
        "/api/admin/platform-providers/embedding",
        headers=student_headers,
        json={
            "name": "越权",
            "base_url": "https://api.example.com/v1",
            "model": "x",
        },
    )
    assert denied_put.status_code == 403

    # With only a chat model configured, RAG runs using the platform embedding.
    headers = login(client, "s1")
    chat = client.post(
        "/api/settings/providers",
        headers=headers,
        json={
            "name": "我的对话模型",
            "kind": "chat",
            "base_url": "https://api.example.com/v1",
            "api_key": "sk-chat",
            "model": "my-chat",
        },
    )
    assert chat.status_code == 201, chat.text
    ws = client.get("/api/workspaces", headers=headers).json()["data"]["workspaces"][0]
    conv = client.post("/api/conversations", headers=headers, json={"workspace_id": ws["id"]})
    conv_id = conv.json()["data"]["id"]
    answer = client.post(
        f"/api/conversations/{conv_id}/messages/stream",
        headers=headers,
        json={"content": "这门课的核心概念是什么？"},
    )
    assert answer.status_code == 200, answer.text
    from tests.test_agent_rag import _parse_sse

    events = _parse_sse(answer.text)
    meta = dict(events)["meta"]
    assert meta["route"] == "rag"
    assert meta["mode"] == "refused"

    # Deleting the platform rerank default makes it unavailable again.
    admin_headers = login(client, "admin1")
    deleted = client.delete(
        "/api/admin/platform-providers/rerank", headers=admin_headers
    )
    assert deleted.status_code == 200, deleted.text
    assert deleted.json()["data"]["deleted"] is True
    headers = login(client, "s1")
    final = client.get("/api/agent/status", headers=headers).json()["data"]
    assert final["rerank_configured"] is False
    assert final["embedding_source"] == "user"


def test_teacher_opens_course_publishes_document_and_student_joins(client, ctx, admin):
    for account_id, role in (("t1", "teacher"), ("s1", "student"), ("s2", "student")):
        ctx.create_account(account_id, PASSWORD, role=role, display_name=account_id)

    teacher = login(client, "t1")
    empty = client.get("/api/teaching/courses", headers=teacher)
    assert empty.status_code == 200, empty.text
    assert empty.json()["data"]["courses"] == []

    created = client.post(
        "/api/teaching/courses",
        headers=teacher,
        json={"code": "TEA101", "name": "校本课程", "term": "2026 秋", "visibility": "enrolled"},
    )
    assert created.status_code == 201, created.text
    course = created.json()["data"]
    course_id = course["id"]
    invite = course["invite_code"]
    assert len(invite) == 8
    assert course["students"] == 0

    duplicate = client.post(
        "/api/teaching/courses",
        headers=teacher,
        json={"code": "TEA101", "name": "重复课程", "term": "2026 秋", "visibility": "enrolled"},
    )
    assert duplicate.status_code == 409

    # Teachers upload and publish their own course material.
    uploaded = client.post(
        f"/api/courses/{course_id}/documents",
        headers=teacher,
        json={
            "title": "第一讲讲义",
            "doc_type": "md",
            "content": "本课程采用反转课堂模式，期末考试重点考察第三章的案例分析。",
        },
    )
    assert uploaded.status_code == 201, uploaded.text
    doc = uploaded.json()["data"]
    assert doc["status"] == "pending_review"
    reviewed = client.post(
        f"/api/documents/{doc['id']}/review",
        headers=teacher,
        json={"decision": "approve"},
    )
    assert reviewed.status_code == 200, reviewed.text
    assert reviewed.json()["data"]["status"] == "published"

    # Students cannot list teaching courses or open an enrolled course before joining.
    student = login(client, "s1")
    denied_list = client.get("/api/teaching/courses", headers=student)
    assert denied_list.status_code == 403
    denied_course = client.post(
        "/api/teaching/courses",
        headers=student,
        json={"code": "BAD101", "name": "越权开课", "term": "2026 秋"},
    )
    assert denied_course.status_code == 403
    denied_docs = client.get(f"/api/courses/{course_id}/documents", headers=student)
    assert denied_docs.status_code == 403

    # Join by invite code (case-insensitive) and read published material after joining.
    joined = client.post(
        "/api/courses/join", headers=student, json={"code": invite.lower()}
    )
    assert joined.status_code == 200, joined.text
    assert joined.json()["data"]["joined"] is True
    assert joined.json()["data"]["already_member"] is False
    again = client.post("/api/courses/join", headers=student, json={"code": invite})
    assert again.json()["data"]["already_member"] is True
    docs_now = client.get(f"/api/courses/{course_id}/documents", headers=student)
    assert docs_now.status_code == 200, docs_now.text
    assert [item["title"] for item in docs_now.json()["data"]["documents"]] == ["第一讲讲义"]

    library = client.get("/api/course-library", headers=student).json()["data"]
    official = {item["id"]: item for item in library["official"]}
    assert official[course_id]["joined"] is True
    assert official[course_id]["can_join"] is False

    # Public courses can be joined directly; invalid invite codes return 404.
    headers_admin = login(client, "admin1")
    public = client.post(
        "/api/courses",
        headers=headers_admin,
        json={"code": "PUB101", "name": "公开示例课", "term": "2026 秋", "visibility": "public"},
    )
    assert public.status_code == 201, public.text
    public_id = public.json()["data"]["id"]

    other = login(client, "s2")
    lib_before = client.get("/api/course-library", headers=other).json()["data"]
    pub_before = {item["id"]: item for item in lib_before["official"]}[public_id]
    assert pub_before["joined"] is False and pub_before["can_join"] is True
    assert client.get(f"/api/courses/{public_id}/documents", headers=other).status_code == 403

    joined_public = client.post("/api/courses/join", headers=other, json={"course_id": public_id})
    assert joined_public.status_code == 200, joined_public.text
    assert client.get(f"/api/courses/{public_id}/documents", headers=other).status_code == 200
    lib_after = client.get("/api/course-library", headers=other).json()["data"]
    pub_after = {item["id"]: item for item in lib_after["official"]}[public_id]
    assert pub_after["joined"] is True

    bad_invite = client.post("/api/courses/join", headers=other, json={"code": "ZZZZZZZZ"})
    assert bad_invite.status_code == 404
    enrolled_by_id = client.post(
        "/api/courses/join", headers=other, json={"course_id": course_id}
    )
    assert enrolled_by_id.status_code == 403

    # Teacher sees the updated stats.
    teacher = login(client, "t1")
    listed = client.get("/api/teaching/courses", headers=teacher).json()["data"]["courses"]
    assert len(listed) == 1
    assert listed[0]["students"] == 1
    assert listed[0]["documents"] == 1 and listed[0]["published_documents"] == 1
