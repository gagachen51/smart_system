#!/usr/bin/env python3
"""Online backup, restore and integrity check using the project settings."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from smart_system.app.config import AppSettings  # noqa: E402
from smart_system.core.db.backup import (  # noqa: E402
    backup_sqlite,
    integrity_check,
    prune_backups,
    restore_sqlite,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="SQLite backup and restore")
    parser.add_argument("--db", default=None, help="Database path override (relative to project root)")
    parser.add_argument("--out", default="backup", help="Backup output directory")
    parser.add_argument("--keep", type=int, default=0, help="Remove backups older than N days")
    parser.add_argument("--restore", default=None, help="Backup file to restore")
    parser.add_argument("--to", default=None, help="Restore target path")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    settings = AppSettings.from_env()
    if args.db:
        settings = settings.with_db(args.db)

    if args.restore:
        if not args.to:
            print("ERROR: --restore requires --to", file=sys.stderr)
            return 2
        target = restore_sqlite(args.restore, settings.resolve_path(args.to))
        print(f"RESTORED={target}")
        print(f"INTEGRITY={integrity_check(target)}")
        return 0

    db_path = settings.resolve_db_path()
    out_dir = settings.resolve_path(args.out)
    target = backup_sqlite(db_path, out_dir, prefix="app")
    removed = prune_backups(out_dir, args.keep, prefix="app")
    print(f"BACKUP={target}")
    print(f"INTEGRITY={integrity_check(target)}")
    if args.keep > 0:
        print(f"PRUNED={removed}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
