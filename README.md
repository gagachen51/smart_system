# 面向课程学习的智能问答与知识检索系统

小组 25 课程项目：基于**本课程真实资料**的智能问答与知识检索。系统以“混合检索 + 引用溯源 + 无依据拒答 + 教师审核发布”控制幻觉，学生通过浏览器即可检索资料、提问并获得带参考来源卡片的回答。

- 成员：`陈景标`、`沈家炜`、`陈高阳`、`刘建修`
- 当前阶段：需求分析已定稿；系统概要设计 v1.0；Sprint 1 工程骨架
- 一期范围：SRS 的 P0 + P1 核心项；P2（信用分/申诉/封禁/评价低分关注/多版本精确下架）不做

## 技术栈

| 层 | 选型 |
|---|---|
| 后端 | Python 3.12 + FastAPI（REST + SSE）+ SQLAlchemy 2.0 + Pydantic |
| 数据库 | SQLite（开发/演示，WAL + busy_timeout=5000）或 MySQL（部署） |
| 检索 | Chroma（本地持久化向量库）+ rank_bm25 + jieba 双路召回 |
| 文档解析 | PyMuPDF / python-docx，按标题/代码块/公式边界语义分块 500~800 字 |
| 前端 | 原生 ES Modules（由 `prototype/` 迁移重构，零构建；POST SSE 用 fetch + ReadableStream） |
| 测试/CI | pytest、node:test、GitHub Actions |

## 功能分支与当前分工

分支按功能域命名，不绑定个人；人员调整只换负责人，不改分支名。

| 分支 | 范围 | 当前主责 |
|---|---|---|
| `main` | 可交付、受保护 | 全组 |
| `feature/auth-doc-pipeline` | 认证鉴权、课程权限、资料入库流水线、DT-04 下架事务 | 陈景标 |
| `feature/rag-qa-engine` | Chroma+BM25 混合检索、SSE 问答、配额、纠错闭环 | 沈家炜 |
| `feature/web-frontend` | 原生 ES Modules 生产前端、SSE 打字机、参考来源卡片 | 陈高阳 |
| `feature/platform-ops` | 数据底座、FAQ/未命中/看板/参数/审计、测试与容器化 | 刘建修 |

协作流程、PR 规范与 Agent 指令模板见 [docs/TEAM_WORKFLOW.md](docs/TEAM_WORKFLOW.md)。

## 核心文档索引

| 文档 | 说明 |
|---|---|
| [需求规格说明书.md](需求规格说明书.md) | SRS v1.0（含 V-13 修订），需求基线 |
| [A-需求分析质量验证报告.md](A-需求分析质量验证报告.md) | 需求分析质量验证、状态转换、场景走查、V-13 |
| [B-AI智能体使用验证报告.md](B-AI智能体使用验证报告.md) | AI 关键任务交互、风险说明、证据索引 |
| [系统概要设计说明书.md](系统概要设计说明书.md) | 四层架构、RAG 链路、11 张核心表、API 契约、分工排期 |
| [docs/TEAM_WORKFLOW.md](docs/TEAM_WORKFLOW.md) | 四人并行开发与 Agent 协同指南 |
| [docs/tasks/TASK-01-auth-doc-pipeline.md](docs/tasks/TASK-01-auth-doc-pipeline.md) | 认证鉴权、课程权限、资料流水线与 DT-04 下架事务任务书 |
| [docs/tasks/TASK-02-rag-qa-engine.md](docs/tasks/TASK-02-rag-qa-engine.md) | 混合检索、SSE 问答、配额与纠错闭环任务书 |
| [docs/tasks/TASK-03-web-frontend.md](docs/tasks/TASK-03-web-frontend.md) | 原生 ES Modules 前端、SSE 打字机与参考来源卡片任务书 |
| [docs/tasks/TASK-04-platform-ops.md](docs/tasks/TASK-04-platform-ops.md) | 数据底座、FAQ/未命中/看板/参数/审计/评测/Docker 任务书 |
| [prototype/README.md](prototype/README.md) | 需求验证原型说明与测试 |
| [backend/README.md](backend/README.md) | 后端骨架、种子与启动说明 |
| [web/README.md](web/README.md) | 前端骨架、Mock 模式与 SSE 说明 |

图模型：`models/src/*.puml`，导出：`models/export/*.svg` / `*.png`（含 G-01~G-07、HLD-01、HLD-02）。

## 四步本地启动

### 1. 安装依赖

```bash
python -m pip install -r backend/requirements.txt
```

### 2. 复制环境变量模板

```bash
# Windows PowerShell / CMD
copy .env.example .env
# macOS / Linux
cp .env.example .env
```

`.env` 中至少确认：

```text
LLM_API_KEY=your_api_key_here
LLM_BASE_URL=https://api.openai.com/v1
LLM_MODEL=gpt-4o-mini
JWT_SECRET=dev-only-change-me
DATABASE_URL=sqlite:///./data/app.db
```

> 不要提交真实 `.env` 或 API Key；仓库只保留 `.env.example`。

### 3. 一键建库与种子

```bash
python backend/scripts/seed.py
```

种子会重建 `data/app.db` 与 `data/chroma/`，写入 2 门课程、7 个账号、7 份资料、22 个切片、2 条 FAQ、系统参数与 22 条 Chroma 向量。演示密码统一为 `Passw0rd!`。

### 4. 启动后端与前端

```bash
# 后端（FastAPI）
python -m uvicorn app.main:app --reload --app-dir backend
# 打开 http://127.0.0.1:8000/docs

# 前端（另开终端；原生 ES Modules 需要 HTTP 环境）
python -m http.server 8080 --directory web
# 打开 http://127.0.0.1:8080/
# 无后端演示：http://127.0.0.1:8080/?mock=1
```

## 测试

```bash
# 需求验证原型
node --test prototype/tests/*.cjs

# 后端（有测试时；当前可先跑编译）
pytest backend/tests
python -m compileall -q backend
```

## 目录速览

```text
backend/     FastAPI + SQLAlchemy + 11 张核心表 + seed
web/         原生 ES Modules 生产前端
prototype/   需求验证原型（保留为证据，不接生产 API）
models/      PlantUML 源文件与 SVG/PNG 导出
docs/        团队协作指南
attachments/ 需求分析附件与证据（只读）
```

> 已定稿的 SRS/A/B 报告与 `attachments/` 不要在开发分支中修改；设计变更写入 `系统概要设计说明书.md` 或新增 ADR。
