"""Online SQLite backup, restore and integrity helpers."""

from __future__ import annotations

import datetime as dt
import shutil
import sqlite3
from pathlib import Path


def integrity_check(path: Path | str) -> str:
    conn = sqlite3.connect(str(path))
    try:
        row = conn.execute("PRAGMA integrity_check").fetchone()
        return str(row[0]) if row else "unknown"
    finally:
        conn.close()


def backup_sqlite(
    db_path: Path | str,
    out_dir: Path | str,
    *,
    prefix: str = "app",
) -> Path:
    source_path = Path(db_path).expanduser().resolve()
    if not source_path.exists():
        raise FileNotFoundError(f"Database does not exist: {source_path}")
    output_dir = Path(out_dir).expanduser().resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    stamp = dt.datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    target = output_dir / f"{prefix}-{stamp}.db"

    source = sqlite3.connect(str(source_path))
    destination = sqlite3.connect(str(target))
    try:
        with destination:
            source.backup(destination)
        destination.execute("PRAGMA journal_mode=DELETE")
        destination.commit()
    finally:
        destination.close()
        source.close()

    status = integrity_check(target)
    if status != "ok":
        raise RuntimeError(f"Backup integrity check failed: {status} ({target})")
    return target


def restore_sqlite(backup_path: Path | str, target_path: Path | str) -> Path:
    source_path = Path(backup_path).expanduser().resolve()
    target = Path(target_path).expanduser().resolve()
    if not source_path.exists():
        raise FileNotFoundError(f"Backup does not exist: {source_path}")
    status = integrity_check(source_path)
    if status != "ok":
        raise RuntimeError(f"Backup is corrupt: {status} ({source_path})")
    target.parent.mkdir(parents=True, exist_ok=True)
    for suffix in ("", "-wal", "-shm"):
        candidate = Path(str(target) + suffix)
        if candidate.exists():
            candidate.unlink()

    source = sqlite3.connect(str(source_path))
    destination = sqlite3.connect(str(target))
    try:
        with destination:
            source.backup(destination)
    finally:
        destination.close()
        source.close()

    restored_status = integrity_check(target)
    if restored_status != "ok":
        raise RuntimeError(f"Restored database integrity check failed: {restored_status}")
    return target


def duplicate_file(source: Path | str, target: Path | str) -> Path:
    destination = Path(target).expanduser().resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(Path(source), destination)
    return destination


def prune_backups(out_dir: Path | str, keep_days: int, *, prefix: str = "app") -> int:
    if keep_days <= 0:
        return 0
    cutoff = dt.datetime.now() - dt.timedelta(days=keep_days)
    removed = 0
    for item in sorted(Path(out_dir).glob(f"{prefix}-*.db")):
        if dt.datetime.fromtimestamp(item.stat().st_mtime) < cutoff:
            item.unlink()
            removed += 1
    return removed
