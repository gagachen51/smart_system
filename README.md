# smart_system

面向课程学习的智能问答与知识检索系统。当前版本交付阶段 0–4：课程权限与课程页（阶段 3），以及账号与课程管理、课程资料、检索问答和对应前端视图（阶段 4）。学生可查看已选及公开课程、浏览已发布资料、检索并提问；教师可管理本人授课课程的名册与资料；系统管理员可管理全部课程与账号。

## 本地运行

需要 Python 3.11+。运行前端测试需要 Node.js 22+。以下命令使用已激活的 Python 虚拟环境。

```bash
python -m pip install -r requirements.txt
python run.py init-db
python run.py init-admin
python run.py doctor
python run.py serve --port 8010
```

访问 `http://127.0.0.1:8010/`。初始管理员凭据写入 `initial_admin_credentials.txt`，首次登录后需改密并重新登录。需要演示课程、演示账号与示例资料时，按[部署与运维](docs/DEPLOY_AND_OPS.md)运行 `scripts/seed_demo.py`。

```bash
python -m pytest -q
node --test tests/frontend.test.cjs tests/frontend_content.test.cjs
python -X utf8 scripts/verify_release.py
```

## 项目导航

- [成员对接](docs/HANDOFF.md)与[项目文档索引](docs/README.md)
- [团队并行工作流（Phase 0 冻结）](docs/TEAM_WORKFLOW.md)与[基线对齐 ADR](docs/ADR-001-baseline-alignment.md)
- [TASK-01 认证/资料流水线](docs/tasks/TASK-01-auth-doc-pipeline.md) · [TASK-02 检索问答/SSE/纠错](docs/tasks/TASK-02-rag-qa-engine.md) · [TASK-03 原生前端](docs/tasks/TASK-03-web-frontend.md) · [TASK-04 平台运营/交付](docs/tasks/TASK-04-platform-ops.md)
- `src/smart_system/` 包含业务应用（`app/`）和通用内核（`core/`）。
- `scripts/` 包含启动、演示数据、备份、评测和发布自检脚本。
- `tests/` 包含后端和前端测试；`prototype/` 与定稿需求文档为只读归档。

## 并行开发约定

- 4 条功能分支：`feature/auth-doc-pipeline`（陈景标）、`feature/rag-qa-engine`（沈家炜）、`feature/web-frontend`（陈高阳）、`feature/platform-ops`（刘建修），均从最新 `main` 重切。
- 共享文件已冻结：`src/smart_system/app/domain/ports.py`、`app/storage/migrations.py`、`app/service/container.py`、`app/api/app.py`、`app/api/schemas_content.py`、`app/domain/rules.py`、`core/http/app.py`、`core/config.py` 等；各分支只改自己任务书的 Writable 清单。
- 任何契约（端口签名、迁移、路由前缀、错误码、参数白名单）变更必须先提协调 PR，并同步 [ADR-001](docs/ADR-001-baseline-alignment.md) 与任务书；禁止直接 push `main`。
- 只读归档：`需求规格说明书.md`、`A-需求分析质量验证报告.md`、`B-AI智能体使用验证报告.md`、`attachments/`、`prototype/`、`docs/ADR-001-baseline-alignment.md`。
- 禁止提交 `*.db`、`*.db-wal`、`*.db-shm`、`data/chroma/`、`storage/documents/` 真实文件、真实 `.env` 与真实 API Key；禁止实现 P2（信用分、申诉、双重封禁、学生评价/低分关注、抽检、多版本精确下架过滤）。
