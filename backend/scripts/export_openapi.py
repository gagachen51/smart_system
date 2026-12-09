"""从 FastAPI 自动导出 OpenAPI JSON（仅归档时由 TASK-04 运行）。

用法：
    python backend/scripts/export_openapi.py
    python backend/scripts/export_openapi.py --output docs/api/openapi.json

说明：
- 契约唯一源是 FastAPI 路由 + Pydantic DTO；
- 各 feature 分支禁止手工维护同一份 openapi.yaml；
- 本脚本只在需要归档/评审时运行，不作为每次 PR 的必跑步骤。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
BACKEND_DIR = ROOT_DIR / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.main import app  # noqa: E402


def export(output: Path) -> Path:
    output.parent.mkdir(parents=True, exist_ok=True)
    schema = app.openapi()
    output.write_text(json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description="Export FastAPI OpenAPI JSON")
    parser.add_argument(
        "--output",
        type=Path,
        default=ROOT_DIR / "docs" / "api" / "openapi.json",
        help="输出路径（默认 docs/api/openapi.json）",
    )
    args = parser.parse_args()
    path = export(args.output)
    print(f"OpenAPI exported: {path}")
    print(f"paths: {len(app.openapi().get('paths', {}))}")


if __name__ == "__main__":
    main()
