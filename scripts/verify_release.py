#!/usr/bin/env python3
"""Release smoke verification in an isolated temporary directory.

It never touches the development database.  Steps:
  init-db twice -> init-admin -> doctor -> backup/restore drill ->
  pytest -> Node frontend tests -> development database untouched check.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))


class StepFailed(RuntimeError):
    pass


def _run(
    cmd: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    label: str,
    expected: int = 0,
) -> subprocess.CompletedProcess[str]:
    print(f"\n=== {label} ===", flush=True)
    print("$ " + " ".join(str(part) for part in cmd), flush=True)
    result = subprocess.run(
        cmd,
        cwd=str(cwd),
        env=env,
        text=True,
        encoding="utf-8",
        errors="replace",
        capture_output=True,
    )
    if result.stdout:
        print(result.stdout.rstrip(), flush=True)
    if result.stderr:
        print(result.stderr.rstrip(), file=sys.stderr, flush=True)
    if result.returncode != expected:
        raise StepFailed(f"{label} exited with {result.returncode}, expected {expected}")
    return result


def _line_value(output: str, key: str) -> str | None:
    prefix = key + "="
    for line in output.splitlines():
        if line.startswith(prefix):
            return line[len(prefix) :].strip()
    return None


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Release verification in a temporary directory")
    parser.add_argument("--allow-missing-node", action="store_true", help="Continue when Node is unavailable")
    parser.add_argument("--keep-workdir", action="store_true", help="Keep the temporary directory")
    args = parser.parse_args(argv)

    meta = json.loads((ROOT / "project.json").read_text(encoding="utf-8"))
    prefix = str(meta["env_prefix"])
    python = sys.executable
    run_py = ROOT / "run.py"
    dev_db = ROOT / "var" / "app.db"
    dev_before = (dev_db.exists(), dev_db.stat().st_mtime_ns if dev_db.exists() else 0,
                  dev_db.stat().st_size if dev_db.exists() else 0)

    workdir = Path(tempfile.mkdtemp(prefix="smart-system-release-")).resolve()
    db_path = workdir / "release.db"
    credentials_path = workdir / "admin_credentials.txt"
    env = os.environ.copy()
    env[f"{prefix}_ENV"] = "test"
    env[f"{prefix}_ENV_FILE"] = str(workdir / "missing.env")
    env[f"{prefix}_DB_PATH"] = str(db_path)
    env[f"{prefix}_CREDENTIALS_PATH"] = str(credentials_path)
    env[f"{prefix}_SCHEDULER_ENABLED"] = "false"
    env["PYTHONDONTWRITEBYTECODE"] = "1"

    node_skipped = False
    failed = False
    print(f"ROOT={ROOT}")
    print(f"WORKDIR={workdir}")

    try:
        first = _run([python, str(run_py), "--db", str(db_path), "init-db"], cwd=ROOT, env=env, label="init-db (1/2)")
        if "APPLIED=" not in first.stdout:
            raise StepFailed("init-db did not report APPLIED")
        second = _run([python, str(run_py), "--db", str(db_path), "init-db"], cwd=ROOT, env=env, label="init-db (2/2, idempotency)")
        if "APPLIED=[]" not in second.stdout:
            raise StepFailed("second init-db was not idempotent: APPLIED was not []")

        admin = _run([python, str(run_py), "--db", str(db_path), "init-admin"], cwd=ROOT, env=env, label="init-admin")
        if "INITIAL_ADMIN_CREATED=true" not in admin.stdout:
            raise StepFailed("initial administrator was not created")
        if not credentials_path.exists():
            raise StepFailed("one-time credentials file was not written")

        doctor = _run([python, str(run_py), "--db", str(db_path), "doctor"], cwd=ROOT, env=env, label="doctor")
        if "DOCTOR_OK=true" not in doctor.stdout:
            raise StepFailed("doctor did not report DOCTOR_OK=true")

        backup_step = _run(
            [python, str(ROOT / "scripts" / "backup.py"), "--db", str(db_path), "--out", str(workdir / "backups")],
            cwd=ROOT,
            env=env,
            label="backup",
        )
        backup_path = _line_value(backup_step.stdout, "BACKUP")
        if not backup_path or not Path(backup_path).exists():
            raise StepFailed("backup path was not reported or does not exist")

        from smart_system.core.db.backup import integrity_check

        print(f"BACKUP_INTEGRITY={integrity_check(backup_path)}")
        if integrity_check(backup_path) != "ok":
            raise StepFailed("backup integrity_check failed")

        # Simulate loss of the live database, then restore from the backup.
        for suffix in ("", "-wal", "-shm"):
            candidate = Path(str(db_path) + suffix)
            if candidate.exists():
                candidate.unlink()
        restored_path = workdir / "restored.db"
        restore_step = _run(
            [
                python,
                str(ROOT / "scripts" / "backup.py"),
                "--restore",
                backup_path,
                "--to",
                str(restored_path),
            ],
            cwd=ROOT,
            env=env,
            label="restore drill",
        )
        if "INTEGRITY=ok" not in restore_step.stdout:
            raise StepFailed("restored database integrity check failed")
        restored_doctor = _run(
            [python, str(run_py), "--db", str(restored_path), "doctor"],
            cwd=ROOT,
            env=env,
            label="doctor on restored database",
        )
        if "DOCTOR_OK=true" not in restored_doctor.stdout:
            raise StepFailed("doctor failed on restored database")
        print("BACKUP_RESTORE_DRILL=ok")

        _run([python, "-m", "pytest", "-q"], cwd=ROOT, env=env, label="pytest")

        node = shutil.which("node")
        if node is None:
            node_skipped = True
            print("NODE_TESTS=SKIPPED reason=\"node executable not found\"", flush=True)
            print(
                "\nSKIPPED: node executable was not found; frontend tests were NOT run.",
                flush=True,
            )
            if args.allow_missing_node:
                print(
                    "EXIT_POLICY: continue and report PASSED_WITH_SKIPPED because --allow-missing-node was passed.",
                    flush=True,
                )
            else:
                print(
                    "EXIT_POLICY: fail (exit 2) because Node is required unless --allow-missing-node is passed.",
                    flush=True,
                )
        else:
            tests = sorted(str(path.relative_to(ROOT)) for path in (ROOT / "tests").glob("*.test.cjs"))
            if not tests:
                raise StepFailed("no frontend .test.cjs files were found")
            node_result = _run(
                [node, "--test", *tests],
                cwd=ROOT,
                env=env,
                label="Node frontend tests",
            )
            stats: dict[str, int] = {}
            for key in ("tests", "pass", "fail", "skipped"):
                match = re.search(
                    rf"(?m)^\s*(?:[ℹ#]\s*)?{key}\s+(\d+)\s*$",
                    node_result.stdout,
                )
                if match:
                    stats[key] = int(match.group(1))
            if "tests" not in stats or "pass" not in stats:
                raise StepFailed("could not parse the Node test summary line")
            print(
                "NODE_TESTS="
                f"{stats['tests']} passed={stats['pass']} failed={stats.get('fail', 0)} "
                f"skipped={stats.get('skipped', 0)}",
                flush=True,
            )
            print(f"NODE={node}", flush=True)

        dev_after = (dev_db.exists(), dev_db.stat().st_mtime_ns if dev_db.exists() else 0,
                     dev_db.stat().st_size if dev_db.exists() else 0)
        if dev_after != dev_before:
            raise StepFailed(f"development database changed: {dev_db}")
        print("DEV_DB_UNTOUCHED=true", flush=True)
    except StepFailed as exc:
        failed = True
        print(f"\nRESULT=FAILED\nREASON={exc}", file=sys.stderr)
    finally:
        if not args.keep_workdir and not failed:
            shutil.rmtree(workdir, ignore_errors=True)
            print("WORKDIR_REMOVED=true")
        else:
            print(f"WORKDIR_RETAINED={workdir}")

    if failed:
        return 1
    if node_skipped and not args.allow_missing_node:
        print("RESULT=FAILED_MISSING_NODE")
        return 2
    print("RESULT=" + ("PASSED_WITH_SKIPPED" if node_skipped else "PASSED"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
