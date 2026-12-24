import pytest

from smart_system.app.domain.models import Role, Visibility
from smart_system.app.domain.rules import can_discover_course, can_view_course
from smart_system.core.auth.service import create_account
from tests.helpers import PASSWORD, login


@pytest.mark.parametrize(
    ("role", "visibility", "is_member", "expected"),
    [
        (Role.STUDENT, Visibility.PUBLIC, False, False),
        (Role.STUDENT, Visibility.PUBLIC, True, True),
        (Role.STUDENT, Visibility.ENROLLED, True, True),
        (Role.STUDENT, Visibility.ENROLLED, False, False),
        (Role.TEACHER, Visibility.PUBLIC, False, False),
        (Role.TEACHER, Visibility.ENROLLED, True, True),
        (Role.ADMIN, Visibility.ENROLLED, False, True),
    ],
)
def test_course_visibility_rule(role, visibility, is_member, expected):
    assert can_view_course(role, visibility, is_member) is expected


@pytest.mark.parametrize(
    ("role", "visibility", "is_member", "expected"),
    [
        (Role.STUDENT, Visibility.PUBLIC, False, True),
        (Role.STUDENT, Visibility.PUBLIC, True, True),
        (Role.STUDENT, Visibility.ENROLLED, False, False),
        (Role.TEACHER, Visibility.PUBLIC, False, False),
        (Role.ADMIN, Visibility.ENROLLED, False, True),
    ],
)
def test_course_discoverability_rule(role, visibility, is_member, expected):
    assert can_discover_course(role, visibility, is_member) is expected


@pytest.mark.parametrize(
    ("role", "codes"),
    [
        (Role.STUDENT, ["A"]),
        (Role.TEACHER, ["B"]),
        (Role.ADMIN, ["A", "B", "C"]),
    ],
)
def test_course_visibility_uses_current_role_and_memberships(client, ctx, role, codes):
    account = ctx.create_account("member", PASSWORD, role=role)
    with ctx.db.transaction() as conn:
        conn.executemany(
            "INSERT INTO courses (id, code, name, term, visibility) VALUES (?, ?, ?, ?, ?)",
            [(3, "C", "Public", "Fall", "public"), (2, "B", "Taught", "Fall", "enrolled"),
             (1, "A", "Enrolled", "Fall", "enrolled")],
        )
        conn.executemany(
            "INSERT INTO course_members (course_id, account_id, relation) VALUES (?, ?, ?)",
            [(1, account.id, "student"), (2, account.id, "teacher")],
        )

    login(client, account.id)
    response = client.get("/api/courses")
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    content = response.json()
    assert content["ok"] is True
    assert [course["code"] for course in content["data"]["courses"]] == codes
    assert set(content["data"]["courses"][0]) == {"id", "code", "name", "term", "visibility"}


def test_no_course_access_returns_empty_list(client, ctx):
    account = ctx.create_account("teacher", PASSWORD, role=Role.TEACHER)
    with ctx.db.transaction() as conn:
        conn.execute("INSERT INTO courses (code, name, term, visibility) VALUES ('C', 'Public', 'Fall', 'public')")
    login(client, account.id)
    assert client.get("/api/courses").json()["data"] == {"courses": []}


def test_account_without_application_profile_is_denied(client, ctx):
    with ctx.db.transaction() as conn:
        account = create_account(conn, "unassigned", PASSWORD, now=ctx.clock.now())
    login(client, account.id)
    response = client.get("/api/courses")
    assert response.status_code == 403
    assert response.json()["error"]["rule"] == "PR-03"


def test_public_course_content_requires_membership(client, ctx, admin):
    """Public courses are discoverable/joinable without an invite code, but content stays member-only."""

    ctx.create_account("outsider", PASSWORD, role=Role.STUDENT, display_name="Outsider")
    admin_headers = login(client, "admin1")
    created = client.post(
        "/api/courses",
        headers=admin_headers,
        json={"code": "OPEN101", "name": "公开示例课", "term": "2026 秋", "visibility": "public"},
    )
    assert created.status_code == 201, created.text
    course_id = created.json()["data"]["id"]
    doc = client.post(
        f"/api/courses/{course_id}/documents",
        headers=admin_headers,
        json={"title": "公开课讲义", "doc_type": "md", "content": "公开课资料内容，加入后才可见。"},
    )
    assert doc.status_code == 201, doc.text
    document_id = doc.json()["data"]["id"]
    assert (
        client.post(
            f"/api/documents/{document_id}/review",
            headers=admin_headers,
            json={"decision": "approve"},
        ).status_code
        == 200
    )

    student = login(client, "outsider")
    # The course library still lists public courses so students can join them explicitly.
    library = client.get("/api/course-library", headers=student).json()["data"]
    item = next(entry for entry in library["official"] if entry["id"] == course_id)
    assert item["joined"] is False and item["can_join"] is True

    # Content and Agent usage require membership: everything is blocked before joining.
    assert client.get("/api/courses", headers=student).json()["data"]["courses"] == []
    assert client.get(f"/api/courses/{course_id}/documents", headers=student).status_code == 403
    assert client.get(f"/api/documents/{document_id}", headers=student).status_code == 403
    assert client.get(f"/api/documents/{document_id}/download", headers=student).status_code == 403
    denied_workspace = client.post(
        "/api/workspaces",
        headers=student,
        json={"name": "未加入课程", "course_ids": [course_id], "include_timetable": False},
    )
    assert denied_workspace.status_code == 403

    # Joining a public course needs no invite code and unlocks its content.
    joined = client.post("/api/courses/join", headers=student, json={"course_id": course_id})
    assert joined.status_code == 200, joined.text
    listed = client.get("/api/courses", headers=student).json()["data"]["courses"]
    assert [entry["id"] for entry in listed] == [course_id]
    assert client.get(f"/api/courses/{course_id}/documents", headers=student).status_code == 200
    assert client.get(f"/api/documents/{document_id}", headers=student).status_code == 200
    assert client.get(f"/api/documents/{document_id}/download", headers=student).status_code == 200
    workspace = client.post(
        "/api/workspaces",
        headers=student,
        json={"name": "加入后可学", "course_ids": [course_id], "include_timetable": False},
    )
    assert workspace.status_code == 201, workspace.text
