from __future__ import annotations

from tests.helpers import PASSWORD, login


def test_unauthenticated_requests_return_401(client):
    response = client.get("/api/courses")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_logout_requires_csrf_and_clears_session(client, admin):
    admin_headers = login(client, "admin1")
    no_csrf = client.post("/api/auth/logout")
    assert no_csrf.status_code == 403
    assert no_csrf.json()["error"]["code"] == "CSRF_FAILED"

    assert client.get("/api/courses").status_code == 200
    assert client.post("/api/auth/logout", headers=admin_headers).status_code == 200
    assert client.get("/api/courses").status_code == 401


def test_forced_password_change_gate(client, ctx):
    ctx.create_account(
        "fresh1",
        PASSWORD,
        role="student",
        must_change_password=True,
    )
    headers = login(client, "fresh1", PASSWORD)

    gated = client.get("/api/courses", headers=headers)
    assert gated.status_code == 403
    assert gated.json()["error"]["code"] == "PASSWORD_CHANGE_REQUIRED"

    me = client.get("/api/auth/me", headers=headers)
    assert me.status_code == 200

    changed = client.post(
        "/api/auth/change-password",
        headers=headers,
        json={"old_password": PASSWORD, "new_password": "NewPass456!"},
    )
    assert changed.status_code == 200

    stale = client.get("/api/auth/me", headers=headers)
    assert stale.status_code == 401

    new_headers = login(client, "fresh1", "NewPass456!")
    assert client.get("/api/courses", headers=new_headers).status_code == 200


def test_initial_admin_is_created_once_with_random_credentials(ctx):
    first = ctx.bootstrap_admin()
    assert first.created is True
    assert first.account_id == "admin"
    with ctx.engine(write=False) as engine:
        assert engine.list_visible_courses("admin") == []
    assert first.password and len(first.password) >= 12
    assert first.credentials_path.exists()
    content = first.credentials_path.read_text(encoding="utf-8")
    assert f"account={first.account_id}" in content
    assert f"password={first.password}" in content

    second = ctx.bootstrap_admin()
    assert second.created is False
    assert second.password is None
    assert first.credentials_path.read_text(encoding="utf-8") == content
