# 小组 25 四人并行开发与 Agent 协同指南

> 项目：面向课程学习的智能问答与知识检索系统
> 成员：`陈景标`、`沈家炜`、`陈高阳`、`刘建修`
> 分支模型：`main` + 4 条功能特性分支（不绑个人姓名，人员可动态调整）
> 适用阶段：Sprint 1~3（2 周 / 14 天）

---

## 1. 分支模型

| 分支 | 用途 | 当前主责 | 说明 |
|---|---|---|---|
| `main` | 可交付、受保护 | 全组 | 只接受通过 CI 与 Review 的 PR；Sprint 末打 tag |
| `feature/auth-doc-pipeline` | 认证鉴权、课程权限、资料入库流水线与 DT-04 下架事务 | 陈景标 | 认证/课程/资料/审核/下架 |
| `feature/rag-qa-engine` | Chroma + BM25 混合检索、SSE 流式问答、配额与纠错闭环 | 沈家炜 | 检索/问答/引用/纠错 |
| `feature/web-frontend` | 原生 ES Modules 生产前端、SSE 打字机渲染与参考来源卡片 | 陈高阳 | `web/` 前端与交互 |
| `feature/platform-ops` | 数据底座、FAQ/未命中/看板/参数/审计接口、测试与容器化部署 | 刘建修 | 数据/运营/CI/部署 |

> **命名原则**：分支按功能域命名，不绑定个人。人员调整时只更换分支负责人，不改分支名。
> **不设长期 `dev` 分支**：每日通过 PR 合并到 `main`，避免双主线漂移。

### 1.1 四份独立任务书（Agent 直接执行）

| 分支 | 任务书 | 当前主责 |
|---|---|---|
| `feature/auth-doc-pipeline` | [TASK-01-auth-doc-pipeline.md](tasks/TASK-01-auth-doc-pipeline.md) | 陈景标 |
| `feature/rag-qa-engine` | [TASK-02-rag-qa-engine.md](tasks/TASK-02-rag-qa-engine.md) | 沈家炜 |
| `feature/web-frontend` | [TASK-03-web-frontend.md](tasks/TASK-03-web-frontend.md) | 陈高阳 |
| `feature/platform-ops` | [TASK-04-platform-ops.md](tasks/TASK-04-platform-ops.md) | 刘建修 |

> 每份任务书含 7 个标准章节：模块定位/分支、公共红线、文件与表边界、API 契约、核心逻辑与 Sprint 拆分、Agent Prompt、Git/PR 步骤；可直接复制 Prompt 给对应 Agent。

---

## 2. 六条全局公共约束（所有分支、所有 Agent 必须遵守）

1. **严禁修改已定稿的需求文档与附件**：`需求规格说明书.md`、`A-需求分析质量验证报告.md`、`B-AI智能体使用验证报告.md`、`attachments/` 只读；设计变更写入 `系统概要设计说明书.md` 或新 ADR。
2. **严禁提交本地数据库、向量库与真实密钥**：不得提交 `*.db`、`*.db-wal`、`*.db-shm`、`data/chroma/`、`storage/documents/` 下的真实文件、`.env`、任何真实 `LLM_API_KEY`；只提交 `.env.example`。
3. **不开发 P2 功能**：信用分、申诉、双重 3 次封禁、评价/低分关注、抽检、多版本精确下架过滤一律不进入一期；数据库只保留注释/扩展说明。
4. **审计与通知走统一接口**：业务模块只能调用 `AuditService.write()` 与 `NotificationPort`；P0 的 `NotificationPort` 是空适配器（只写事件日志），不得直接 `INSERT notifications`。三者协议统一从 `backend/app/services/ports.py` 导入，禁止各自重定义同名 Protocol。
5. **业务规则只在 Service 层实现一处**：路由层只做参数校验/鉴权/序列化；前端不得复制业务规则；页面只负责展示与调用。
6. **契约先行**：接口以 FastAPI 路由 + Pydantic DTO 为唯一源，运行时自动生成 `/openapi.json`；禁止各分支手工维护同一份 `openapi.yaml`。需要归档时由 TASK-04 运行 `backend/scripts/export_openapi.py`。跨模块接口变更需 2 人 Review。

---

## 3. 功能模块负责表

| 成员 | 分支 | 负责接口 | 负责表 | 核心实现约束 |
|---|---|---|---|---|
| 陈景标 | `feature/auth-doc-pipeline` | `/auth/login`、`/me`、`/courses`、`/courses/{id}/documents`、`/documents/{id}/retry`、`/review`、`/offline`、`/admin/users` | `users`、`courses`、`course_members`、`documents`、`chunks`（结构） | 单 JWT 24h；BackgroundTasks 解析/向量化；整份 Document 审核/下架；DT-04 事务；SQLite WAL/busy_timeout |
| 沈家炜 | `feature/rag-qa-engine` | `/courses/{id}/search`、`/chunks/{id}`、`/courses/{id}/qa/stream`、`/qa*`、`/corrections*` | `qa_records`、`qa_citations`、`corrections`；更新 `chunks.version` | Chroma+BM25 融合；topK=5；阈值 0.55 候选；2 轮 Query 改写；SSE `references/delta/done/error`；下架保护 |
| 陈高阳 | `feature/web-frontend` | 消费全部 P0/P1 接口 | 无（只读 API） | 原生 ES Modules；`fetch`+`ReadableStream` 解析 POST SSE；参考来源卡片；错误码提示；不引入 Vue/Vite |
| 刘建修 | `feature/platform-ops` | FAQ/未命中/看板/参数/审计；可选通知/反馈 | `faqs`、`system_params`、`audit_logs`；可选 `notifications`/`feedbacks` | `Base.metadata.create_all()` + `seed.py`；看板 5 项指标；审计统一入口；CI/容器化 |

> **共享基础设施（main 已冻结）**：`backend/app/services/ports.py`（`RetrievalIndexPort`/`AuditPort`/`NotificationPort` + Stub）、`backend/app/integrations/embedding.py`（无 Key 本地回退）、`backend/scripts/export_openapi.py`（归档导出）。各分支只导入，不重定义。

---

## 4. 日常 Git 流程（可直接复制）

### 4.1 开始一天的工作

```bash
git checkout main
git pull --ff-only origin main
git checkout feature/<your-branch>
git rebase main
git status
```

### 4.2 提交

```bash
git status
git diff
git add <files>
git commit -m "feat(scope): 简短说明 (FR-xx/BR-xx)"
git push origin feature/<your-branch>
```

提交信息建议：

- `feat(auth): 实现本地账号登录与 JWT`
- `feat(doc): 上传后进入处理中并支持重试`
- `feat(rag): 接入 Chroma+BM25 混合检索`
- `feat(web): SSE 打字机与参考来源卡片`
- `test(platform): 增加 seed 与 API 集成测试`
- `chore(ci): 增加 main 分支 CI`

### 4.3 发起 PR

1. 目标分支：`main`；
2. 标题：`[feature/<branch>] 简短说明`；
3. 描述必须写：关联 FR/BR/ST、改动范围、如何验证、是否改路由/DTO、是否涉及 P2（应为“否”）；
4. 至少 1 名非作者 Review；跨模块/契约改动 2 名；
5. CI 通过后才能合并；
6. 合并方式：Squash merge（保持 `main` 历史清晰）。

### 4.4 冲突处理

```bash
git checkout feature/<your-branch>
git fetch origin
git rebase origin/main
# 解决冲突后
git add <files>
git rebase --continue
git push --force-with-lease origin feature/<your-branch>
```

> 只允许对自己负责的 feature 分支使用 `--force-with-lease`；禁止 force push `main`。

---

## 5. PR 检查清单

- [ ] 未修改 SRS/A/B/attachments；
- [ ] 未提交 `.db`、`data/chroma/`、`.env`、真实 Key；
- [ ] 未引入 P2 功能；
- [ ] 业务规则只在 Service 层实现；
- [ ] 审计/通知走 `AuditService`/`NotificationPort`，协议从 `backend/app/services/ports.py` 导入；
- [ ] 路由/DTO 已更新，`/openapi.json` 自动生成；未手工修改 `openapi.yaml`；
- [ ] `node --test prototype/tests/*.cjs` 通过；
- [ ] `pytest backend/tests` 通过（无测试时 CI 跳过）；
- [ ] 至少 1 名 Reviewer 通过。

---

## 6. 给各 Agent 的任务指令模板

> 使用方法：把对应代码块复制给该成员的 Agent；Agent 必须在指定分支工作，先读约束，再改代码，最后跑测试并报告 diff。  
> **所有模板共同前提**：不得修改 `需求规格说明书.md`、`A-需求分析质量验证报告.md`、`B-AI智能体使用验证报告.md`、`attachments/`；不得提交 `.db`/`chroma`/`.env`；不得实现 P2。

### 6.1 陈景标 / `feature/auth-doc-pipeline`

```text
你是小组 25 的后端工程师，负责分支 feature/auth-doc-pipeline。
项目根目录：C:\Users\Duck\Desktop\专业
先阅读：系统概要设计说明书.md 第 3.2/3.7/3.8/4.3/5.2 节、backend/app/models/、backend/app/db.py、backend/scripts/seed.py。
任务：实现认证、课程权限、资料入库流水线、审核/驳回/整份下架（DT-04）。
约束：
1) 单 JWT 24h，不建 refresh_tokens；密码 bcrypt；
2) 上传后用 FastAPI BackgroundTasks 执行解析/分块/向量化；状态只暴露 uploaded/processing/process_failed/pending_review/rejected/published/offline；无真实 LLM_API_KEY 时使用 embedding.get_embedding_vector 的本地回退；
3) 审核/驳回/下架以整份 documents 为粒度；下架同事务关闭 correcting 的 corrections、qa 恢复 answered、禁止 chunk.version+1；通知只调用 NotificationPort 空适配器，不写 notifications 表；
4) SQLite 连接必须 WAL + busy_timeout=5000；发布/下架后调用 RetrievalIndexPort.invalidate_bm25(course_id)；
5) 从 backend/app/services/ports.py 导入 RetrievalIndexPort/AuditPort/NotificationPort，禁止重定义；
6) 不修改需求文档与 attachments，不提交 .db/chroma/.env。
交付：backend/app/api/auth.py、courses.py、documents.py；services/auth_service.py、document_service.py；pytest 用例；路由/DTO 完成后由 FastAPI 生成 /openapi.json，禁止手工改 openapi.yaml。
完成后运行 pytest（或说明 backend/tests 为空）并报告改动文件、测试结果、未完成项。
```

### 6.2 沈家炜 / `feature/rag-qa-engine`

```text
你是小组 25 的 RAG 工程师，负责分支 feature/rag-qa-engine。
项目根目录：C:\Users\Duck\Desktop\专业
先阅读：系统概要设计说明书.md 第 3.3~3.7、4.3、5.2~5.5 节、backend/app/models/、backend/scripts/seed.py、web/js/sse.js。
任务：实现 Chroma+BM25 混合检索、topK/阈值拒答、2 轮 Query 改写、SSE 问答、配额、引用快照、纠错采纳/驳回。
约束：
1) 只检索已发布 Document 的 Chunk；Chroma metadata 过滤 course_id/doc_id/status；
2) 融合分 = 0.6*向量归一 + 0.4*BM25 归一；topK=5；阈值从 system_params.sim_threshold 读取（默认 0.55，含边界）；
3) SSE 事件顺序 references→delta→done；异常 error；前置校验失败返回 4xx JSON，不建流；
4) 配额原子更新 users.quota_date/quota_used；FAQ 命中不扣配额；拒答计入；
5) 纠错采纳前检查 documents.status != offline；下架后拒绝并 closed；发布/下架/纠错后调用 invalidate_bm25(course_id)；
6) 从 backend/app/services/ports.py 导入 RetrievalIndexPort/AuditPort/NotificationPort，禁止重定义；
7) 不修改需求文档与 attachments，不提交 .db/chroma/.env。
交付：backend/app/api/search.py、qa.py、corrections.py；services/retrieval_service.py、qa_service.py、correction_service.py；integrations/chroma.py、bm25.py；pytest 用例；路由/DTO 完成后由 FastAPI 生成 /openapi.json，禁止手工改 openapi.yaml。
完成后运行 pytest 并报告改动文件、测试结果、未完成项。
```

### 6.3 陈高阳 / `feature/web-frontend`

```text
你是小组 25 的前端工程师，负责分支 feature/web-frontend。
项目根目录：C:\Users\Duck\Desktop\专业
先阅读：系统概要设计说明书.md 第 2.5、3.6、5.2~5.6 节、web/README.md、web/js/*.js、prototype/index.html。
任务：把 web/ 骨架扩展为可联调的生产前端：登录、课程、检索、SSE 问答应答、参考来源卡片、历史/收藏、资料管理、纠错/FAQ/看板页面。
约束：
1) 只用原生 ES Modules，不引入 Vue/Vite/Webpack；
2) POST SSE 用 fetch + ReadableStream，不用 EventSource；事件 references/delta/done/error；
3) 参考来源卡片展示资料名、章节、位置、片段、相似度，可点开原文；
4) 错误码按 code 提示（QUOTA_EXCEEDED/NO_EVIDENCE/CORRECTION_CLOSED_BY_OFFLINE 等）；不复制业务规则；
5) 不修改需求文档与 attachments，不提交 .db/chroma/.env。
交付：web/index.html、web/css/style.css、web/js/api.js、sse.js、store.js、views/*、components/*；D1~D2 先用 ?mock=1 演示。
完成后用 node --input-type=module --check 检查每个 js 文件，并报告改动文件与未完成项。
```

### 6.4 刘建修 / `feature/platform-ops`

```text
你是小组 25 的平台工程师，负责分支 feature/platform-ops。
项目根目录：C:\Users\Duck\Desktop\专业
先阅读：系统概要设计说明书.md 第 3.8、4.2~4.4、5.2、6.4 节、backend/app/models/、backend/scripts/seed.py、.github/workflows/ci.yml。
任务：维护数据底座与运营接口：FAQ、未命中、看板 5 项指标、参数、审计；维护 seed/CI/容器化；为其他分支提供可复用 Repository/AuditService。
约束：
1) 11 张核心表不随意增表；P1 可选 notifications/feedbacks 后置；P2 不建表；
2) 看板只统计总提问数、命中率、拒答率、未命中热点词、资料数量；不实现评价/低分关注/引用排行；
3) 审计统一 AuditService；通知 P0 空适配器；
4) seed.py 必须可重复执行，重建 SQLite + Chroma 22 个切片；
5) CI 在 push/PR 到 main 时跑 node tests + pytest（无后端用例则跳过）；
6) 不修改需求文档与 attachments，不提交 .db/chroma/.env。
交付：backend/app/api/faqs.py、dashboard.py、admin.py；services/faq_service.py、dashboard_service.py、param_service.py、audit_service.py；tests；可选的 Dockerfile/docker-compose。
完成后运行 seed + pytest 并报告改动文件、测试结果、未完成项。
```

---

## 7. 每日同步与合并窗口

| 时间 | 动作 | 负责人 |
|---|---|---|
| 每天开始 | `git pull --ff-only origin main`；`git rebase main` | 各成员 |
| 每天 17:30 | 自查 PR 清单、跑本地测试 | 各成员 |
| 每天 18:00 | 提交/更新 PR，CI 通过后合并到 `main` | 各成员 + Reviewer |
| 每周五 | 回顾冲突、检查 `/openapi.json` 与 DTO、整理下周任务 | 刘建修汇总 |

> 如果当天无法合并，必须在 PR 描述中写明阻塞点与下一步，不得把未通过 CI 的代码合入 `main`。
