#!/usr/bin/env python3
"""Insert synthetic examples for the course catalog."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from smart_system.app.service.container import build_context, load_settings  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Install sample courses in a local demo database")
    parser.add_argument("--db", help="Database path override")
    args = parser.parse_args()
    settings = load_settings(args.db)
    if settings.is_production or not settings.demo_mode:
        parser.error("Demo seed requires development/test and SMART_SYSTEM_DEMO_MODE=true")

    context = build_context(settings)
    context.initialize()
    with context.db.transaction() as connection:
        connection.executemany(
            """
            INSERT INTO courses (code, name, term, visibility) VALUES (?, ?, ?, ?)
            ON CONFLICT(code) DO NOTHING
            """,
            (
                ("DEMO-CS102", "数据库原理", "教学演示", "enrolled"),
                ("DEMO-SE101", "软件工程", "教学演示", "public"),
            ),
        )
    print("DEMO_COURSES_READY=true")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
