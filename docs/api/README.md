# API 契约目录

- **唯一源**：FastAPI 路由 + Pydantic DTO（`backend/app/api/`、`backend/app/schemas/`）。
- **在线契约**：后端启动后访问 `/openapi.json`（Swagger UI：`/docs`）。
- **归档导出**：仅在需要归档/评审时由 TASK-04 运行：

```bash
python backend/scripts/export_openapi.py
# 默认输出 docs/api/openapi.json
```

- **禁止**：各 feature 分支手工维护同一份 `openapi.yaml`，避免 Git 合并冲突。
- `openapi.json` 为生成物，可按需提交归档；日常开发以路由与 DTO 为准。
