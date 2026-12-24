import pytest

from smart_system.app.domain.models import Role, Visibility
from smart_system.app.domain.rules import can_view_course
from smart_system.core.auth.service import create_account
from tests.helpers import PASSWORD, login


@pytest.mark.parametrize(
    ("role", "visibility", "is_member", "expected"),
    [
        (Role.STUDENT, Visibility.PUBLIC, False, True),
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
    ("role", "codes"),
    [
        (Role.STUDENT, ["A", "C"]),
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
    assert set(content["data"]["courses"][0]) == {
        "id",
        "code",
        "name",
        "term",
        "visibility",
        "schedule",
    }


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
