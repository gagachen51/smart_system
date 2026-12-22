#!/usr/bin/env python3
"""Create a new project from this template with safe identifier replacement.

Reads the source metadata from ``project.json`` so the script still works if a
generated project is later used as a template.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
from pathlib import Path

PACKAGE_RE = re.compile(r"^[a-z][a-z0-9_]*$")
PREFIX_RE = re.compile(r"^[A-Z][A-Z0-9_]*$")
COMMAND_RE = re.compile(r"^[a-z0-9][a-z0-9-]*$")

EXCLUDED_DIRS = {
    ".git",
    "__pycache__",
    ".pytest_cache",
    ".mypy_cache",
    ".ruff_cache",
    ".venv",
    "venv",
    "var",
    "backup",
    "node_modules",
    ".idea",
    ".vscode",
    "attachments",
    "prototype",
}
EXCLUDED_FILES = {
    "initial_admin_credentials.txt",
    "需求规格说明书.md",
    "A-需求分析质量验证报告.md",
    "B-AI智能体使用验证报告.md",
}
EXCLUDED_SUFFIXES = (".pyc", ".pyo", ".db", ".db-wal", ".db-shm", ".log")


def _slug_package(text: str) -> str:
    raw = re.sub(r"[^a-zA-Z0-9]+", "_", text.strip().lower()).strip("_")
    if not raw:
        raw = "app"
    if raw[0].isdigit():
        raw = "app_" + raw
    return raw


def _load_meta(root: Path) -> dict:
    return json.loads((root / "project.json").read_text(encoding="utf-8"))


def _ignore(_directory: str, names: list[str]) -> set[str]:
    ignored: set[str] = set()
    for name in names:
        if name in EXCLUDED_DIRS or name in EXCLUDED_FILES:
            ignored.add(name)
        elif (name == ".env" or name.startswith(".env.")) and name != ".env.example":
            ignored.add(name)
        elif name.endswith(EXCLUDED_SUFFIXES):
            ignored.add(name)
    return ignored


def _replace_text(path: Path, pattern: re.Pattern[str], replacements: dict[str, str]) -> None:
    try:
        text = path.read_text(encoding="utf-8")
    except (UnicodeDecodeError, OSError):
        return
    updated = pattern.sub(lambda match: replacements[match.group()], text)
    if updated != text:
        path.write_text(updated, encoding="utf-8")


def generate(
    *,
    template_root: Path,
    target: Path,
    display_name: str,
    package: str,
    env_prefix: str,
    command: str,
    dist_name: str,
    description: str,
) -> Path:
    meta = _load_meta(template_root)
    source_package = str(meta["package"])
    source_prefix = str(meta["env_prefix"])
    source_command = str(meta["command"])
    source_name = str(meta["name"])
    source_display = str(meta["display_name"])
    source_description = str(meta.get("description", ""))

    if not PACKAGE_RE.match(package):
        raise ValueError("package must match ^[a-z][a-z0-9_]*$")
    if not PREFIX_RE.match(env_prefix):
        raise ValueError("env-prefix must match ^[A-Z][A-Z0-9_]*$")
    if not COMMAND_RE.match(command):
        raise ValueError("command must match ^[a-z0-9][a-z0-9-]*$")
    if not display_name.strip():
        raise ValueError("display name must not be empty")
    if not dist_name.strip():
        raise ValueError("distribution name must not be empty")

    target = target.expanduser().resolve()
    if target.exists():
        if any(target.iterdir()):
            raise FileExistsError(f"Target directory is not empty: {target}")
        target.rmdir()

    shutil.copytree(template_root, target, ignore=_ignore)

    source_pkg_dir = target / "src" / source_package
    target_pkg_dir = target / "src" / package
    if not source_pkg_dir.is_dir():
        raise FileNotFoundError(f"Source package directory is missing: {source_pkg_dir}")
    if source_pkg_dir != target_pkg_dir:
        source_pkg_dir.rename(target_pkg_dir)

    # Prefer the import name when project metadata uses the same spelling.
    # The manifest and distribution name are written explicitly below.
    replacements: dict[str, str] = {}
    for old, new in (
        (source_package, package),
        (source_command, command),
        (source_display, display_name),
        (source_name, dist_name),
        (template_root.name, target.name),
        (f'ENV_PREFIX = "{source_prefix}"', f'ENV_PREFIX = "{env_prefix}"'),
        (f'DEFAULT_ENV_PREFIX = "{source_prefix}"', f'DEFAULT_ENV_PREFIX = "{env_prefix}"'),
        (f"{source_prefix}_", f"{env_prefix}_"),
    ):
        replacements.setdefault(old, new)
    pattern = re.compile("|".join(re.escape(old) for old in sorted(replacements, key=len, reverse=True)))

    for path in target.rglob("*"):
        if not path.is_file():
            continue
        if any(part in EXCLUDED_DIRS for part in path.relative_to(target).parts):
            continue
        if path.name in EXCLUDED_FILES or path.name.endswith(EXCLUDED_SUFFIXES):
            continue
        _replace_text(path, pattern, replacements)

    # Rewrite metadata explicitly so names are exact even if a source string
    # appeared in an unexpected context.
    meta_path = target / "project.json"
    data = json.loads(meta_path.read_text(encoding="utf-8"))
    data.update(
        {
            "name": dist_name,
            "display_name": display_name,
            "package": package,
            "env_prefix": env_prefix,
            "command": command,
            "description": description,
        }
    )
    meta_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    pyproject_path = target / "pyproject.toml"
    pyproject = pyproject_path.read_text(encoding="utf-8")
    pyproject = re.sub(
        r'(?m)^name = ".*"$', f'name = "{dist_name}"', pyproject, count=1
    )
    escaped_description = description.replace("\\", "\\\\").replace('"', '\\"')
    pyproject = re.sub(
        r'(?m)^description = ".*"$',
        f'description = "{escaped_description}"',
        pyproject,
        count=1,
    )
    pyproject = re.sub(
        rf"(?m)^{re.escape(source_command)} = ",
        f"{command} = ",
        pyproject,
    )
    pyproject = re.sub(
        rf"(?m)^{re.escape(source_display)} = ",
        f"{display_name} = ",
        pyproject,
    )
    pyproject_path.write_text(pyproject, encoding="utf-8")

    # The description in project.json and pyproject was replaced above.
    _ = source_description
    return target


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Generate a new project from this template")
    parser.add_argument("target", nargs="?", help="New project directory")
    parser.add_argument("--target", dest="target_option", default=None, help="New project directory")
    parser.add_argument("--name", default=None, help="Display name")
    parser.add_argument("--package", default=None, help="Python package name under src/")
    parser.add_argument("--env-prefix", default=None, help="Environment variable prefix")
    parser.add_argument("--command", default=None, help="CLI command name")
    parser.add_argument("--dist-name", default=None, help="Distribution name in pyproject.toml")
    parser.add_argument("--description", default=None, help="Project description")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    raw_target = args.target_option or args.target
    if not raw_target:
        print("ERROR: target directory is required", file=sys.stderr)
        return 2
    target = Path(raw_target)
    display_name = args.name or target.name
    package = args.package or _slug_package(target.name)
    env_prefix = args.env_prefix or re.sub(r"[^A-Z0-9_]", "_", package.upper())
    command = args.command or package.replace("_", "-")
    dist_name = args.dist_name or command
    description = args.description or f"{display_name} application generated from the template."

    template_root = Path(__file__).resolve().parents[1]
    try:
        created = generate(
            template_root=template_root,
            target=target,
            display_name=display_name,
            package=package,
            env_prefix=env_prefix,
            command=command,
            dist_name=dist_name,
            description=description,
        )
    except (ValueError, FileExistsError, FileNotFoundError, OSError) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1

    print(f"CREATED={created}")
    print(f"PACKAGE={package}")
    print(f"ENV_PREFIX={env_prefix}")
    print(f"COMMAND={command}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
