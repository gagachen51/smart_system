"""Operations console (administrator) API tests."""

from __future__ import annotations

from tests.helpers import PASSWORD, login


def test_admin_overview_and_role_guard(client, ctx, admin):
    ctx.create_account("s1", PASSWORD, role="student", display_name="学生一")
    headers = login(client, "admin1")

    overview = client.get("/api/admin/overview", headers=headers)
    assert overview.status_code == 200, overview.text
    data = overview.json()["data"]
    counts = data["counts"]
    assert counts["accounts"] == 2
    assert counts["students"] == 1
    assert counts["admins"] == 1
    assert counts["courses"] == 0
    assert "recent_audit" in data and isinstance(data["recent_audit"], list)

    accounts = client.get("/api/admin/accounts", headers=headers)
    assert accounts.status_code == 200, accounts.text
    by_id = {item["account_id"]: item for item in accounts.json()["data"]["accounts"]}
    assert set(by_id) == {"admin1", "s1"}
    assert by_id["s1"]["role"] == "student"
    assert by_id["s1"]["conversations"] == 0

    student_headers = login(client, "s1")
    for path in ("/api/admin/overview", "/api/admin/accounts", "/api/admin/audit"):
        denied = client.get(path, headers=student_headers)
        assert denied.status_code == 403, denied.text
    denied_write = client.post(
        "/api/admin/accounts/admin1/status",
        headers=student_headers,
        json={"status": "disabled"},
    )
    assert denied_write.status_code == 403

    admin_headers = login(client, "admin1")
    missing = client.post(
        "/api/admin/accounts/ghost/reset-password", headers=admin_headers
    )
    assert missing.status_code == 404


def test_admin_disable_enable_reset_and_audit(client, ctx, admin):
    ctx.create_account("s1", PASSWORD, role="student", display_name="学生一")
    admin_headers = login(client, "admin1")

    disabled = client.post(
        "/api/admin/accounts/s1/status", headers=admin_headers, json={"status": "disabled"}
    )
    assert disabled.status_code == 200, disabled.text
    assert disabled.json()["data"]["status"] == "disabled"

    # A disabled account can no longer sign in.
    blocked = client.post("/api/auth/login", json={"account": "s1", "password": PASSWORD})
    assert blocked.status_code == 403, blocked.text

    enabled = client.post(
        "/api/admin/accounts/s1/status", headers=admin_headers, json={"status": "active"}
    )
    assert enabled.status_code == 200, enabled.text

    reset = client.post("/api/admin/accounts/s1/reset-password", headers=admin_headers)
    assert reset.status_code == 200, reset.text
    temp = reset.json()["data"]["temporary_password"]
    assert len(temp) >= 12
    assert reset.json()["data"]["must_change_password"] is True

    old_password = client.post("/api/auth/login", json={"account": "s1", "password": PASSWORD})
    assert old_password.status_code == 401

    relogin = client.post("/api/auth/login", json={"account": "s1", "password": temp})
    assert relogin.status_code == 200, relogin.text
    assert relogin.json()["data"]["user"]["must_change_password"] is True

    admin_headers = login(client, "admin1")
    # Self-disable is rejected so the console cannot lock itself out.
    self_disable = client.post(
        "/api/admin/accounts/admin1/status",
        headers=admin_headers,
        json={"status": "disabled"},
    )
    assert self_disable.status_code == 422, self_disable.text

    bad_status = client.post(
        "/api/admin/accounts/s1/status",
        headers=admin_headers,
        json={"status": "deleted"},
    )
    assert bad_status.status_code == 422

    admin_headers = login(client, "admin1")
    audit = client.get("/api/admin/audit", headers=admin_headers, params={"limit": 50})
    assert audit.status_code == 200, audit.text
    events = audit.json()["data"]["events"]
    actions = {event["action"] for event in events}
    assert {"account.disable", "account.enable", "account.reset_password"} <= actions
    reset_events = [event for event in events if event["action"] == "account.reset_password"]
    assert reset_events[0]["target_id"] == "s1"
    assert "temporary_password" not in (reset_events[0]["details"] or {})

    filtered = client.get(
        "/api/admin/audit", headers=admin_headers, params={"q": "reset_password"}
    )
    assert filtered.status_code == 200
    only = filtered.json()["data"]["events"]
    assert only and all("reset_password" in event["action"] for event in only)


def test_admin_can_manage_official_courses_but_student_cannot(client, ctx, admin):
    ctx.create_account("s1", PASSWORD, role="student", display_name="学生一")
    admin_headers = login(client, "admin1")

    created = client.post(
        "/api/courses",
        headers=admin_headers,
        json={"code": "OPS101", "name": "运营示例课程", "term": "2026 秋", "visibility": "enrolled"},
    )
    assert created.status_code == 201, created.text
    course_id = created.json()["data"]["id"]

    updated = client.put(
        f"/api/courses/{course_id}",
        headers=admin_headers,
        json={"visibility": "public"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["data"]["visibility"] == "public"

    student_headers = login(client, "s1")
    denied = client.post(
        "/api/courses",
        headers=student_headers,
        json={"code": "BAD101", "name": "越权课程", "term": "2026 秋", "visibility": "public"},
    )
    assert denied.status_code == 403


def test_admin_knowledge_models_and_system_snapshots(client, ctx, admin):
    ctx.create_account("t1", PASSWORD, role="teacher", display_name="教师一")
    headers = login(client, "admin1")

    course = client.post(
        "/api/courses",
        headers=headers,
        json={"code": "OPS201", "name": "运维课程", "term": "2026 秋", "visibility": "public"},
    )
    assert course.status_code == 201, course.text

    teacher_headers = login(client, "t1")
    provider = client.post(
        "/api/settings/providers",
        headers=teacher_headers,
        json={
            "name": "我的对话服务",
            "kind": "chat",
            "base_url": "https://user:secret@api.example.com/v1?key=leak",
            "api_key": "sk-super-secret-key",
            "model": "demo-chat",
            "is_default": True,
        },
    )
    assert provider.status_code == 201, provider.text

    headers = login(client, "admin1")
    knowledge = client.get("/api/admin/knowledge", headers=headers)
    assert knowledge.status_code == 200, knowledge.text
    data = knowledge.json()["data"]
    assert data["courses"][0]["code"] == "OPS201"
    assert data["courses"][0]["published_documents"] == 0
    assert data["custom_courses"] == []
    for key in (
        "documents_by_status",
        "chunks_total",
        "published_chunks",
        "embedded_document_chunks",
        "embedded_custom_chunks",
        "custom_course_total",
    ):
        assert key in data

    models = client.get("/api/admin/models", headers=headers)
    assert models.status_code == 200, models.text
    snapshot = models.json()["data"]
    assert snapshot["by_kind"]["chat"] == {"providers": 1, "accounts": 1}
    item = snapshot["providers"][0]
    assert item["owner_id"] == "t1"
    assert item["base_url"] == "https://api.example.com/v1"
    raw = models.text
    assert "sk-super-secret-key" not in raw
    assert "secret@" not in raw
    assert "key=leak" not in raw

    system = client.get("/api/admin/system", headers=headers)
    assert system.status_code == 200, system.text
    info = system.json()["data"]
    assert info["db"]["schema_versions"]["app"] >= 7
    assert info["db"]["size_bytes"] > 0
    assert info["vector_store"]["mode"] in {"embedded", "remote"}
    assert info["retrieval"]["top_k"] >= 1

    teacher_headers = login(client, "t1")
    for path in ("/api/admin/knowledge", "/api/admin/models", "/api/admin/system"):
        denied = client.get(path, headers=teacher_headers)
        assert denied.status_code == 403, denied.text


def test_admin_knowledge_models_and_system_snapshots(client, ctx, admin):
    ctx.create_account("t1", PASSWORD, role="teacher", display_name="教师一")
    headers = login(client, "admin1")

    course = client.post(
        "/api/courses",
        headers=headers,
        json={"code": "OPS201", "name": "运维课程", "term": "2026 秋", "visibility": "public"},
    )
    assert course.status_code == 201, course.text

    teacher_headers = login(client, "t1")
    provider = client.post(
        "/api/settings/providers",
        headers=teacher_headers,
        json={
            "name": "我的对话服务",
            "kind": "chat",
            "base_url": "https://user:secret@api.example.com/v1?key=leak",
            "api_key": "sk-super-secret-key",
            "model": "demo-chat",
            "is_default": True,
        },
    )
    assert provider.status_code == 201, provider.text

    headers = login(client, "admin1")
    knowledge = client.get("/api/admin/knowledge", headers=headers)
    assert knowledge.status_code == 200, knowledge.text
    data = knowledge.json()["data"]
    assert data["courses"][0]["code"] == "OPS201"
    assert data["courses"][0]["published_documents"] == 0
    assert data["custom_courses"] == []
    for key in (
        "documents_by_status",
        "chunks_total",
        "published_chunks",
        "embedded_document_chunks",
        "embedded_custom_chunks",
        "custom_course_total",
    ):
        assert key in data

    models = client.get("/api/admin/models", headers=headers)
    assert models.status_code == 200, models.text
    snapshot = models.json()["data"]
    assert snapshot["by_kind"]["chat"] == {"providers": 1, "accounts": 1}
    item = snapshot["providers"][0]
    assert item["owner_id"] == "t1"
    assert item["base_url"] == "https://api.example.com/v1"
    raw = models.text
    assert "sk-super-secret-key" not in raw
    assert "secret@" not in raw
    assert "key=leak" not in raw

    system = client.get("/api/admin/system", headers=headers)
    assert system.status_code == 200, system.text
    info = system.json()["data"]
    assert info["db"]["schema_versions"]["app"] >= 7
    assert info["db"]["size_bytes"] > 0
    assert info["vector_store"]["mode"] in {"embedded", "remote"}
    assert info["retrieval"]["top_k"] >= 1

    teacher_headers = login(client, "t1")
    for path in ("/api/admin/knowledge", "/api/admin/models", "/api/admin/system"):
        denied = client.get(path, headers=teacher_headers)
        assert denied.status_code == 403, denied.text
