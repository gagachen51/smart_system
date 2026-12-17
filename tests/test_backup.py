from __future__ import annotations

from pathlib import Path

from smart_system.app.storage.repository import SqliteRepository
from smart_system.core.audit import AuditWriter
from smart_system.core.db.backup import (
    backup_sqlite,
    duplicate_file,
    integrity_check,
    restore_sqlite,
)
from smart_system.core.db.database import Database
from tests.helpers import NOW


def test_backup_delete_live_copy_restore_and_integrity_check(ctx, admin, tmp_path):
    with ctx.db.transaction() as conn:
        conn.execute("INSERT INTO courses (code, name, term) VALUES ('CS101', 'Database', 'Fall')")
        AuditWriter(conn).write(
            actor_id=admin.id, actor_role=admin.role, action="test.course_seeded",
            target_type="course", target_id="CS101", now=NOW,
        )
    db_path = ctx.settings.resolve_db_path()

    backup_path = backup_sqlite(db_path, tmp_path / "backups", prefix="app")
    assert backup_path.exists()
    assert integrity_check(backup_path) == "ok"

    safety_copy = duplicate_file(backup_path, tmp_path / "safety" / "copy.db")
    assert integrity_check(safety_copy) == "ok"

    # Simulate loss of the live database copy.
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(db_path) + suffix)
        if candidate.exists():
            candidate.unlink()
    assert not db_path.exists()

    restored_path = restore_sqlite(safety_copy, tmp_path / "restored.db")
    assert integrity_check(restored_path) == "ok"
    restored_db = Database(restored_path)
    with restored_db.read() as conn:
        courses = SqliteRepository(conn).list_courses()
        audit_count = conn.execute("SELECT COUNT(*) AS c FROM audit_logs").fetchone()["c"]
    assert [course.name for course in courses] == ["Database"]
    assert audit_count == 1
