from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CORE = ROOT / "src" / "smart_system" / "core"
APP = ROOT / "src" / "smart_system" / "app"

WEB_FRAMEWORKS = {"fastapi", "starlette", "uvicorn"}
NON_WEB_MODULES = (
    CORE / "config.py",
    CORE / "errors.py",
    CORE / "types.py",
    CORE / "logging_setup.py",
    CORE / "security.py",
    CORE / "audit.py",
    CORE / "params.py",
    CORE / "db",
    CORE / "reporting",
)


def _python_files(target: Path) -> list[Path]:
    if target.is_file():
        return [target]
    return sorted(target.rglob("*.py"))


def _absolute_roots(tree: ast.AST) -> list[str]:
    roots: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            roots.extend(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
            roots.append(node.module.split(".")[0])
    return roots


def _imports_application(tree: ast.AST) -> list[str]:
    offenders: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                name = alias.name
                if name == "app" or name.startswith("app.") or name.startswith("smart_system.app"):
                    offenders.append(name)
        elif isinstance(node, ast.ImportFrom):
            module = node.module or ""
            if module == "app" or module.startswith("app.") or module.startswith("smart_system.app"):
                offenders.append(module)
            if node.level and not module:
                for alias in node.names:
                    if alias.name == "app":
                        offenders.append("relative import app")
    return offenders


def test_non_web_core_modules_do_not_import_web_frameworks():
    offenders: list[tuple[str, str]] = []
    checked = 0
    for target in NON_WEB_MODULES:
        for path in _python_files(target):
            checked += 1
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for root in _absolute_roots(tree):
                if root in WEB_FRAMEWORKS:
                    offenders.append((str(path.relative_to(ROOT)), root))
    assert checked > 0
    assert offenders == [], f"Web framework imports leaked into non-web core modules: {offenders}"


def test_web_framework_imports_are_confined_to_http_and_auth_routes():
    allowed = CORE / "http"
    offenders: list[tuple[str, str]] = []
    for path in sorted(CORE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        roots = [root for root in _absolute_roots(tree) if root in WEB_FRAMEWORKS]
        if not roots:
            continue
        is_http = allowed in path.parents
        is_auth_routes = path == CORE / "auth" / "routes.py"
        if not (is_http or is_auth_routes):
            offenders.append((str(path.relative_to(ROOT)), ",".join(sorted(set(roots)))))
    assert offenders == [], f"Web imports outside core/http or core/auth/routes.py: {offenders}"


def test_core_does_not_import_application_package():
    offenders: list[tuple[str, list[str]]] = []
    for path in sorted(CORE.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        imported = _imports_application(tree)
        if imported:
            offenders.append((str(path.relative_to(ROOT)), imported))
    assert offenders == [], f"core must not import app: {offenders}"


def test_app_uses_package_qualified_imports_not_top_level_core_or_app():
    offenders: list[str] = []
    for path in sorted(APP.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    if alias.name in {"core", "app"} or alias.name.startswith(("core.", "app.")):
                        offenders.append(f"{path.relative_to(ROOT)}: import {alias.name}")
            elif isinstance(node, ast.ImportFrom):
                if node.level == 0 and node.module:
                    root = node.module.split(".")[0]
                    if root in {"core", "app"}:
                        offenders.append(f"{path.relative_to(ROOT)}: from {node.module}")
    assert offenders == [], f"Top-level package imports conflict with src layout: {offenders}"
