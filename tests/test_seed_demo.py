"""演示种子：可重复执行，写入演示账号、成员与资料。"""

from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _run(args: list[str], *, env_extra: dict[str, str]) -> subprocess.CompletedProcess[str]:
    env = os.environ.copy()
    env.update(env_extra)
    result = subprocess.run(
        [sys.executable, *args],
        cwd=str(ROOT),
        env=env,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    assert result.returncode == 0, f"CMD={args}\nSTDOUT={result.stdout}\nSTDERR={result.stderr}"
    return result


def test_seed_demo_creates_accounts_members_documents_idempotently(tmp_path):
    db_path = tmp_path / "seed.db"
    env = {
        "SMART_SYSTEM_ENV": "test",
        "SMART_SYSTEM_ENV_FILE": str(tmp_path / "missing.env"),
        "SMART_SYSTEM_DB_PATH": str(db_path),
        "SMART_SYSTEM_DEMO_MODE": "true",
        "PYTHONDONTWRITEBYTECODE": "1",
    }

    first = _run(["scripts/seed_demo.py"], env_extra=env)
    assert "DEMO_COURSES_READY=true" in first.stdout
    assert "DEMO_ACCOUNTS_READY=3" in first.stdout
    assert "DEMO_DOCUMENTS_READY=13" in first.stdout
    assert "DEMO_CHUNKS_READY=33" in first.stdout

    second = _run(["scripts/seed_demo.py"], env_extra=env)
    assert "DEMO_DOCUMENTS_READY=0" in second.stdout
    assert "DEMO_CHUNKS_READY=0" in second.stdout

    connection = sqlite3.connect(db_path)
    try:
        accounts = connection.execute("SELECT COUNT(*) FROM core_accounts").fetchone()[0]
        profiles = connection.execute("SELECT COUNT(*) FROM account_profiles").fetchone()[0]
        courses = connection.execute("SELECT COUNT(*) FROM courses").fetchone()[0]
        members = connection.execute("SELECT COUNT(*) FROM course_members").fetchone()[0]
        documents = connection.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        published = connection.execute(
            "SELECT COUNT(*) FROM documents WHERE status = 'published'"
        ).fetchone()[0]
        chunks = connection.execute("SELECT COUNT(*) FROM chunks").fetchone()[0]
    finally:
        connection.close()
    assert accounts == 3
    assert profiles == 3
    assert courses == 5
    assert members == 8
    assert documents == 13
    assert published == 8
    assert chunks == 33
