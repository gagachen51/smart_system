from __future__ import annotations

from datetime import datetime

NOW = datetime(2026, 1, 15, 9, 0, 0)
PASSWORD = "AdminPass123!"


def login(client, account: str, password: str = PASSWORD) -> dict[str, str]:
    response = client.post("/api/auth/login", json={"account": account, "password": password})
    assert response.status_code == 200, response.text
    token = response.json()["data"]["csrf_token"]
    return {"X-CSRF-Token": token}
