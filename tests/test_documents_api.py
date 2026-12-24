"""阶段 4：课程资料上传、审核、下架与留存清理 API 测试。"""

from __future__ import annotations

from tests.helpers import PASSWORD, login


def _prepare(client, ctx, *, visibility: str = "enrolled"):
    for account_id, role in (("t1", "teacher"), ("s1", "student"), ("s2", "student")):
        ctx.create_account(account_id, PASSWORD, role=role, display_name=account_id)
    admin_headers = login(client, "admin1")
    created = client.post(
        "/api/courses",
        headers=admin_headers,
        json={"code": "SE101", "name": "软件工程", "term": "2026 秋", "visibility": visibility},
    )
    assert created.status_code == 201, created.text
    course_id = created.json()["data"]["id"]
    assert client.post(
        f"/api/courses/{course_id}/members",
        headers=admin_headers,
        json={"account_id": "t1", "relation": "teacher"},
    ).status_code == 201
    assert client.post(
        f"/api/courses/{course_id}/members",
        headers=admin_headers,
        json={"account_id": "s1", "relation": "student"},
    ).status_code == 201
    return course_id, admin_headers


def _upload(client, headers, course_id, *, title="需求分析讲义", content="第一段：需求获取\n\n第二段：需求分析"):
    response = client.post(
        f"/api/courses/{course_id}/documents",
        headers=headers,
        json={"title": title, "doc_type": "md", "content": content},
    )
    return response


def test_teacher_uploads_and_students_only_see_published(client, ctx, admin):
    course_id, admin_headers = _prepare(client, ctx)
    teacher = login(client, "t1")

    uploaded = _upload(client, teacher, course_id)
    assert uploaded.status_code == 201, uploaded.text
    document = uploaded.json()["data"]
    document_id = document["id"]
    assert document["status"] == "pending_review"
    assert document["chunk_count"] == 2
    assert document["uploader_id"] == "t1"
    assert document["char_count"] == len("第一段：需求获取\n\n第二段：需求分析")
    assert document["retention_until"]
    assert document["published_at"] is None

    detail = client.get(f"/api/documents/{document_id}", headers=teacher)
    assert detail.status_code == 200
    assert detail.json()["data"]["content"].startswith("第一段：需求获取")
    assert detail.json()["data"]["chunk_count"] == 2
    assert detail.json()["data"]["can_manage"] is True

    student = login(client, "s1")
    before = client.get(f"/api/courses/{course_id}/documents", headers=student)
    assert before.status_code == 200, before.text
    assert before.json()["data"] == {"documents": [], "can_manage": False}
    hidden = client.get(f"/api/documents/{document_id}", headers=student)
    assert hidden.status_code == 404
    denied = client.post(
        f"/api/documents/{document_id}/review",
        headers=student,
        json={"decision": "approve"},
    )
    assert denied.status_code == 403
    assert denied.json()["error"]["rule"] == "PR-04"

    teacher = login(client, "t1")
    approved = client.post(
        f"/api/documents/{document_id}/review",
        headers=teacher,
        json={"decision": "approve"},
    )
    assert approved.status_code == 200, approved.text
    assert approved.json()["data"]["status"] == "published"
    assert approved.json()["data"]["published_at"] is not None

    student = login(client, "s1")
    listed = client.get(f"/api/courses/{course_id}/documents", headers=student)
    documents = listed.json()["data"]["documents"]
    assert [item["id"] for item in documents] == [document_id]
    assert listed.json()["data"]["can_manage"] is False
    assert client.get(f"/api/documents/{document_id}", headers=student).status_code == 200

    teacher = login(client, "t1")
    offline = client.post(
        f"/api/documents/{document_id}/offline",
        headers=teacher,
        json={"reason": "内容已过时"},
    )
    assert offline.status_code == 200, offline.text
    assert offline.json()["data"]["status"] == "offline"
    assert offline.json()["data"]["reason"] == "内容已过时"
    student = login(client, "s1")
    assert client.get(f"/api/documents/{document_id}", headers=student).status_code == 404
    assert client.get(f"/api/courses/{course_id}/documents", headers=student).json()["data"]["documents"] == []

    with ctx.db.read() as conn:
        actions = [
            row["action"]
            for row in conn.execute(
                "SELECT action FROM audit_logs WHERE target_type = 'document' AND target_id = ? ORDER BY rowid",
                (str(document_id),),
            )
        ]
    assert actions == ["document.upload", "document.review", "document.offline"]


def test_document_validation_and_course_visibility(client, ctx, admin):
    course_id, admin_headers = _prepare(client, ctx)
    teacher = login(client, "t1")

    whitespace = _upload(client, teacher, course_id, title="空白正文", content="   ")
    assert whitespace.status_code == 201, whitespace.text
    assert whitespace.json()["data"]["status"] == "process_failed"
    assert whitespace.json()["data"]["chunk_count"] == 0

    cases = [
        {"title": "x", "doc_type": "md", "content": ""},
        {"title": "x", "doc_type": "pdf", "content": "正文"},
        {"title": "x" * 500, "doc_type": "md", "content": "正文"},
        {"title": "x", "doc_type": "md", "content": "x" * 200_000},
    ]
    for body in cases:
        response = client.post(
            f"/api/courses/{course_id}/documents", headers=teacher, json=body
        )
        assert response.status_code == 422, (body, response.text)

    missing = _upload(client, teacher, 9999)
    assert missing.status_code == 404

    # 无 CSRF 头的写请求被中间件拒绝
    no_csrf = client.post(
        f"/api/courses/{course_id}/documents",
        json={"title": "无令牌", "doc_type": "md", "content": "正文"},
    )
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "CSRF_FAILED"

    # 非成员学生不能访问 enrolled 课程的资料
    outsider = login(client, "s2")
    assert client.get(f"/api/courses/{course_id}/documents", headers=outsider).status_code == 403
    teacher = login(client, "t1")
    published = _upload(client, teacher, course_id, title="已发布", content="已发布正文")
    assert published.status_code == 201, published.text
    document_id = published.json()["data"]["id"]
    assert client.post(
        f"/api/documents/{document_id}/review", headers=teacher, json={"decision": "approve"}
    ).status_code == 200
    outsider = login(client, "s2")
    hidden = client.get(f"/api/documents/{document_id}", headers=outsider)
    assert hidden.status_code == 403
    assert hidden.json()["error"]["rule"] == "BR-11"

    # 公开课程：非成员学生可发现并无需邀请码直接加入，但加入前不能读取资料；加入后只读可见
    admin_headers = login(client, "admin1")
    public_course, _ = _prepare_public(client, admin_headers)
    admin_doc = _upload(client, admin_headers, public_course, title="公开讲义", content="公开课程正文")
    assert admin_doc.status_code == 201, admin_doc.text
    admin_doc_id = admin_doc.json()["data"]["id"]
    assert client.post(
        f"/api/documents/{admin_doc_id}/review",
        headers=admin_headers,
        json={"decision": "approve"},
    ).status_code == 200
    outsider = login(client, "s2")
    assert client.get(f"/api/courses/{public_course}/documents", headers=outsider).status_code == 403
    assert client.get(f"/api/documents/{admin_doc_id}", headers=outsider).status_code == 403
    joined = client.post("/api/courses/join", headers=outsider, json={"course_id": public_course})
    assert joined.status_code == 200, joined.text
    public_list = client.get(f"/api/courses/{public_course}/documents", headers=outsider)
    assert public_list.status_code == 200
    assert [item["id"] for item in public_list.json()["data"]["documents"]] == [admin_doc_id]
    assert public_list.json()["data"]["can_manage"] is False
    assert client.get(f"/api/documents/{admin_doc_id}", headers=outsider).status_code == 200


def _prepare_public(client, admin_headers):
    created = client.post(
        "/api/courses",
        headers=admin_headers,
        json={"code": "SE201", "name": "公开课程", "term": "2026 秋", "visibility": "public"},
    )
    assert created.status_code == 201, created.text
    return created.json()["data"]["id"], admin_headers


def test_document_transitions(client, ctx, admin):
    course_id, _ = _prepare(client, ctx)
    teacher = login(client, "t1")
    document_id = _upload(client, teacher, course_id).json()["data"]["id"]

    retry_too_early = client.post(f"/api/documents/{document_id}/retry", headers=teacher)
    assert retry_too_early.status_code == 409
    assert retry_too_early.json()["error"]["rule"] == "ST-02"
    offline_too_early = client.post(
        f"/api/documents/{document_id}/offline", headers=teacher, json={"reason": "提前下架"}
    )
    assert offline_too_early.status_code == 409
    assert offline_too_early.json()["error"]["rule"] == "ST-02"

    rejected_without_reason = client.post(
        f"/api/documents/{document_id}/review", headers=teacher, json={"decision": "reject", "reason": "  "}
    )
    assert rejected_without_reason.status_code == 422
    assert rejected_without_reason.json()["error"]["rule"] == "BR-18"

    rejected = client.post(
        f"/api/documents/{document_id}/review",
        headers=teacher,
        json={"decision": "reject", "reason": "格式不符合要求"},
    )
    assert rejected.status_code == 200, rejected.text
    assert rejected.json()["data"]["status"] == "rejected"
    assert rejected.json()["data"]["reason"] == "格式不符合要求"
    assert client.post(
        f"/api/documents/{document_id}/review", headers=teacher, json={"decision": "approve"}
    ).status_code == 409
    assert client.post(f"/api/documents/{document_id}/retry", headers=teacher).status_code == 409

    second_id = _upload(client, teacher, course_id, title="第二份", content="第二份正文").json()["data"]["id"]
    assert client.post(
        f"/api/documents/{second_id}/review", headers=teacher, json={"decision": "approve"}
    ).status_code == 200
    blank_reason = client.post(
        f"/api/documents/{second_id}/offline", headers=teacher, json={"reason": "   "}
    )
    assert blank_reason.status_code == 422
    assert blank_reason.json()["error"]["rule"] == "BR-18"
    assert client.post(
        f"/api/documents/{second_id}/offline", headers=teacher, json={"reason": "过期"}
    ).status_code == 200
    assert client.post(
        f"/api/documents/{second_id}/offline", headers=teacher, json={"reason": "重复"}
    ).status_code == 409


def test_retry_process_failed_document(client, ctx, admin):
    course_id, _ = _prepare(client, ctx)
    teacher = login(client, "t1")
    document_id = _upload(client, teacher, course_id, title="处理失败", content="  \n  ").json()["data"]["id"]

    still_failed = client.post(f"/api/documents/{document_id}/retry", headers=teacher)
    assert still_failed.status_code == 422
    assert still_failed.json()["error"]["code"] == "PROCESS_FAILED"
    assert still_failed.json()["error"]["rule"] == "BR-14"
    with ctx.db.read() as conn:
        row = conn.execute("SELECT status FROM documents WHERE id = ?", (document_id,)).fetchone()
    assert row["status"] == "process_failed"

    with ctx.db.transaction() as conn:
        conn.execute(
            "UPDATE documents SET content = ? WHERE id = ?",
            ("修复后的正文内容", document_id),
        )
    retried = client.post(f"/api/documents/{document_id}/retry", headers=teacher)
    assert retried.status_code == 200, retried.text
    assert retried.json()["data"]["status"] == "pending_review"
    assert retried.json()["data"]["chunk_count"] == 1
    with ctx.db.read() as conn:
        chunks = conn.execute(
            "SELECT text FROM chunks WHERE document_id = ?", (document_id,)
        ).fetchall()
    assert [row["text"] for row in chunks] == ["修复后的正文内容"]
    assert client.post(f"/api/documents/{document_id}/retry", headers=teacher).status_code == 409


def test_purge_expired_documents_is_admin_only(client, ctx, admin):
    course_id, admin_headers = _prepare(client, ctx)
    teacher = login(client, "t1")
    document_id = _upload(client, teacher, course_id, title="过期资料", content="过期资料正文").json()["data"]["id"]
    assert client.post(
        f"/api/documents/{document_id}/review", headers=teacher, json={"decision": "approve"}
    ).status_code == 200
    kept_id = _upload(client, teacher, course_id, title="保留资料", content="保留资料正文").json()["data"]["id"]

    with ctx.db.transaction() as conn:
        conn.execute(
            "UPDATE documents SET retention_until = '2020-01-01 00:00:00' WHERE id = ?", (document_id,)
        )
        chunks_before = conn.execute(
            "SELECT COUNT(*) AS c FROM chunks WHERE document_id = ?", (document_id,)
        ).fetchone()["c"]
    assert chunks_before >= 1

    denied = client.post("/api/documents/purge", headers=teacher)
    assert denied.status_code == 403
    assert denied.json()["error"]["rule"] == "PR-04"

    admin_headers = login(client, "admin1")
    purged = client.post("/api/documents/purge", headers=admin_headers)
    assert purged.status_code == 200, purged.text
    assert purged.json()["data"] == {"deleted": 1, "document_ids": [document_id]}
    with ctx.db.read() as conn:
        assert conn.execute("SELECT COUNT(*) AS c FROM documents WHERE id = ?", (document_id,)).fetchone()["c"] == 0
        assert conn.execute("SELECT COUNT(*) AS c FROM chunks WHERE document_id = ?", (document_id,)).fetchone()["c"] == 0
        assert conn.execute("SELECT COUNT(*) AS c FROM documents WHERE id = ?", (kept_id,)).fetchone()["c"] == 1
        actions = [
            row["action"]
            for row in conn.execute("SELECT action FROM audit_logs WHERE action = 'document.purge'")
        ]
    assert actions == ["document.purge"]
