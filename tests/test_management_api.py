"""阶段 4：账号、课程与名册管理 API 测试。"""

from __future__ import annotations

from tests.helpers import PASSWORD, login


def _make(ctx, account_id: str, role: str):
    return ctx.create_account(account_id, PASSWORD, role=role, display_name=account_id)


def _create_course(client, headers, *, code="SE101", name="软件工程", term="2026 秋", visibility="enrolled"):
    response = client.post(
        "/api/courses",
        headers=headers,
        json={"code": code, "name": name, "term": term, "visibility": visibility},
    )
    assert response.status_code == 201, response.text
    return response.json()["data"]["id"]


def test_account_and_course_management_requires_admin(client, ctx, admin):
    _make(ctx, "s1", "student")
    _make(ctx, "t1", "teacher")
    admin_headers = login(client, "admin1")
    course_id = _create_course(client, admin_headers)

    for name in ("s1", "t1"):
        headers = login(client, name)
        for method, path, body in (
            ("GET", "/api/accounts", None),
            ("POST", "/api/accounts", {"account": "x1", "role": "student", "display_name": "X"}),
            ("POST", "/api/courses", {"code": "X1", "name": "X", "term": "T"}),
            ("POST", f"/api/courses/{course_id}/members", {"account_id": "s1", "relation": "student"}),
            (
                "POST",
                f"/api/courses/{course_id}/roster",
                {"members": [{"account_id": "s1", "relation": "student"}]},
            ),
        ):
            response = client.request(method, path, headers=headers, json=body)
            expected_rule = (
                "PR-05"
                if name == "t1" and path.endswith(("/members", "/roster"))
                else "PR-04"
            )
            assert response.status_code == 403, (name, method, path, response.text)
            assert response.json()["error"]["rule"] == expected_rule, (name, path)

    client.cookies.clear()
    anonymous = client.get("/api/accounts")
    assert anonymous.status_code == 401
    assert anonymous.json()["error"]["code"] == "UNAUTHENTICATED"

    admin_headers = login(client, "admin1")
    accounts = client.get("/api/accounts", headers=admin_headers)
    assert accounts.status_code == 200
    payload = accounts.json()["data"]["accounts"]
    assert {item["account_id"] for item in payload} >= {"admin1", "s1", "t1"}
    assert {item["account_id"]: item["role"] for item in payload}["s1"] == "student"

    listed = client.get("/api/courses", headers=admin_headers).json()["data"]["courses"]
    assert any(course["id"] == course_id and course["code"] == "SE101" for course in listed)


def test_create_account_generates_password_and_forces_change(client, ctx, admin):
    admin_headers = login(client, "admin1")
    created = client.post(
        "/api/accounts",
        headers=admin_headers,
        json={"account": "S1", "role": "student", "display_name": "张三"},
    )
    assert created.status_code == 201, created.text
    data = created.json()["data"]
    assert data["account_id"] == "s1"  # 内核账号 id 归一化为小写
    assert data["role"] == "student"
    assert data["generated_password"] is True
    assert data["must_change_password"] is True
    assert data["initial_password"] and len(data["initial_password"]) >= 12
    initial_password = data["initial_password"]

    duplicate = client.post(
        "/api/accounts",
        headers=admin_headers,
        json={"account": "s1", "role": "student", "display_name": "重复"},
    )
    assert duplicate.status_code == 409

    weak = client.post(
        "/api/accounts",
        headers=admin_headers,
        json={"account": "s2", "role": "student", "display_name": "李四", "password": "abcdefgh"},
    )
    assert weak.status_code == 422
    assert weak.json()["error"]["code"] == "WEAK_PASSWORD"

    client.cookies.clear()
    student_headers = login(client, "s1", initial_password)
    gated = client.get("/api/courses", headers=student_headers)
    assert gated.status_code == 403
    assert gated.json()["error"]["code"] == "PASSWORD_CHANGE_REQUIRED"

    with ctx.db.read() as conn:
        actions = {
            row["action"]
            for row in conn.execute(
                "SELECT action FROM audit_logs WHERE target_type = 'account' AND target_id = 's1'"
            )
        }
    assert "account.create" in actions
    assert "password" not in str(actions).lower()


def test_course_create_update_unique_code_and_audit(client, ctx, admin):
    admin_headers = login(client, "admin1")
    created = client.post(
        "/api/courses",
        headers=admin_headers,
        json={
            "code": "SE101",
            "name": "软件工程",
            "term": "2026 秋",
            "schedule": "周一 1-2 节",
        },
    )
    assert created.status_code == 201, created.text
    course = created.json()["data"]
    assert course["visibility"] == "enrolled"
    assert course["schedule"] == "周一 1-2 节"
    course_id = course["id"]

    duplicate = client.post(
        "/api/courses",
        headers=admin_headers,
        json={"code": "SE101", "name": "重复课程", "term": "2026 秋"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["rule"] == "BR-17"

    updated = client.put(
        f"/api/courses/{course_id}",
        headers=admin_headers,
        json={"name": "软件工程（2 版）", "visibility": "public", "schedule": "周三 3-4 节"},
    )
    assert updated.status_code == 200, updated.text
    assert updated.json()["data"]["name"] == "软件工程（2 版）"
    assert updated.json()["data"]["visibility"] == "public"
    assert updated.json()["data"]["term"] == "2026 秋"
    assert updated.json()["data"]["schedule"] == "周三 3-4 节"

    invalid = client.put(
        f"/api/courses/{course_id}", headers=admin_headers, json={"visibility": "private"}
    )
    assert invalid.status_code == 422
    long_schedule = client.put(
        f"/api/courses/{course_id}", headers=admin_headers, json={"schedule": "周" * 81}
    )
    assert long_schedule.status_code == 422
    extra = client.put(f"/api/courses/{course_id}", headers=admin_headers, json={"code": "HACK"})
    assert extra.status_code == 422
    missing = client.put(
        "/api/courses/9999", headers=admin_headers, json={"name": "不存在"}
    )
    assert missing.status_code == 404

    with ctx.db.read() as conn:
        rows = conn.execute(
            "SELECT action, target_id FROM audit_logs WHERE target_type = 'course' ORDER BY rowid"
        ).fetchall()
    assert [row["action"] for row in rows] == ["course.create", "course.update"]
    assert {row["target_id"] for row in rows} == {str(course_id)}


def test_membership_relation_must_match_role_and_cannot_repeat(client, ctx, admin):
    _make(ctx, "s1", "student")
    _make(ctx, "t1", "teacher")
    admin_headers = login(client, "admin1")
    course_id = _create_course(client, admin_headers)

    added = client.post(
        f"/api/courses/{course_id}/members",
        headers=admin_headers,
        json={"account_id": "s1", "relation": "student"},
    )
    assert added.status_code == 201, added.text
    assert added.json()["data"]["account_id"] == "s1"

    duplicate = client.post(
        f"/api/courses/{course_id}/members",
        headers=admin_headers,
        json={"account_id": "s1", "relation": "student"},
    )
    assert duplicate.status_code == 409
    assert duplicate.json()["error"]["rule"] == "BR-12"

    mismatch = client.post(
        f"/api/courses/{course_id}/members",
        headers=admin_headers,
        json={"account_id": "t1", "relation": "student"},
    )
    assert mismatch.status_code == 422
    assert mismatch.json()["error"]["rule"] == "BR-12"

    unknown = client.post(
        f"/api/courses/{course_id}/members",
        headers=admin_headers,
        json={"account_id": "nobody", "relation": "student"},
    )
    assert unknown.status_code == 404

    teacher_added = client.post(
        f"/api/courses/{course_id}/members",
        headers=admin_headers,
        json={"account_id": "t1", "relation": "teacher"},
    )
    assert teacher_added.status_code == 201

    members = client.get(f"/api/courses/{course_id}/members", headers=admin_headers)
    assert members.status_code == 200
    rows = members.json()["data"]["members"]
    assert {(row["account_id"], row["relation"]) for row in rows} == {
        ("s1", "student"),
        ("t1", "teacher"),
    }
    assert all(row["display_name"] for row in rows)

    removed = client.delete(
        f"/api/courses/{course_id}/members",
        headers=admin_headers,
        params={"account_id": "s1", "relation": "student"},
    )
    assert removed.status_code == 200
    again = client.delete(
        f"/api/courses/{course_id}/members",
        headers=admin_headers,
        params={"account_id": "s1", "relation": "student"},
    )
    assert again.status_code == 404
    assert len(client.get(f"/api/courses/{course_id}/members", headers=admin_headers).json()["data"]["members"]) == 1


def test_teacher_manages_only_owned_course_roster(client, ctx, admin):
    _make(ctx, "t1", "teacher")
    _make(ctx, "s1", "student")
    _make(ctx, "s2", "student")
    admin_headers = login(client, "admin1")
    course_one = _create_course(client, admin_headers, code="C1", name="课程一")
    course_two = _create_course(client, admin_headers, code="C2", name="课程二")
    added = client.post(
        f"/api/courses/{course_one}/members",
        headers=admin_headers,
        json={"account_id": "t1", "relation": "teacher"},
    )
    assert added.status_code == 201

    teacher_headers = login(client, "t1")
    own = client.post(
        f"/api/courses/{course_one}/members",
        headers=teacher_headers,
        json={"account_id": "s1", "relation": "student"},
    )
    assert own.status_code == 201, own.text
    assert client.get(f"/api/courses/{course_one}/members", headers=teacher_headers).status_code == 200

    foreign = client.post(
        f"/api/courses/{course_two}/members",
        headers=teacher_headers,
        json={"account_id": "s2", "relation": "student"},
    )
    assert foreign.status_code == 403
    assert foreign.json()["error"]["rule"] == "PR-05"
    assert client.get(f"/api/courses/{course_two}/members", headers=teacher_headers).status_code == 403
    roster = client.post(
        f"/api/courses/{course_two}/roster",
        headers=teacher_headers,
        json={"members": [{"account_id": "s2", "relation": "student"}]},
    )
    assert roster.status_code == 403
    assert roster.json()["error"]["rule"] == "PR-05"
    assert client.put(f"/api/courses/{course_two}", headers=teacher_headers, json={"name": "改"}).status_code == 403

    student_headers = login(client, "s1")
    assert client.post(
        f"/api/courses/{course_one}/members",
        headers=student_headers,
        json={"account_id": "s2", "relation": "student"},
    ).status_code == 403
    assert client.get("/api/accounts", headers=student_headers).status_code == 403
    # 学生仍可查看自己的课程列表（阶段 3 行为不变）。
    assert client.get("/api/courses", headers=student_headers).status_code == 200


def test_roster_import_is_atomic_and_idempotent(client, ctx, admin):
    _make(ctx, "s1", "student")
    _make(ctx, "s2", "student")
    _make(ctx, "t1", "teacher")
    admin_headers = login(client, "admin1")
    course_id = _create_course(client, admin_headers)
    assert client.post(
        f"/api/courses/{course_id}/members",
        headers=admin_headers,
        json={"account_id": "s1", "relation": "student"},
    ).status_code == 201

    payload = {
        "members": [
            {"account_id": "s1", "relation": "student"},
            {"account_id": "s2", "relation": "student"},
            {"account_id": "s2", "relation": "student"},
            {"account_id": "t1", "relation": "teacher"},
        ]
    }
    first = client.post(f"/api/courses/{course_id}/roster", headers=admin_headers, json=payload)
    assert first.status_code == 200, first.text
    assert first.json()["data"] == {"course_id": course_id, "added": 2, "skipped": 1, "total": 3}

    second = client.post(f"/api/courses/{course_id}/roster", headers=admin_headers, json=payload)
    assert second.status_code == 200
    assert second.json()["data"] == {"course_id": course_id, "added": 0, "skipped": 3, "total": 3}

    before = len(client.get(f"/api/courses/{course_id}/members", headers=admin_headers).json()["data"]["members"])
    invalid = client.post(
        f"/api/courses/{course_id}/roster",
        headers=admin_headers,
        json={
            "members": [
                {"account_id": "s2", "relation": "student"},
                {"account_id": "nobody", "relation": "student"},
                {"account_id": "t1", "relation": "student"},
            ]
        },
    )
    assert invalid.status_code == 422
    assert invalid.json()["error"]["code"] == "ROSTER_INVALID"
    assert len(invalid.json()["error"]["details"]["errors"]) == 2
    after = len(client.get(f"/api/courses/{course_id}/members", headers=admin_headers).json()["data"]["members"])
    assert after == before

    with ctx.db.read() as conn:
        rows = conn.execute(
            "SELECT COUNT(*) AS c FROM audit_logs WHERE action = 'roster.import'"
        ).fetchone()
    assert rows["c"] == 2
