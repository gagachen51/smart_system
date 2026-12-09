# TASK-01 认证鉴权 + 课程权限 + 资料入库流水线与下架事务

| 项 | 内容 |
|---|---|
| 任务编号 | `TASK-01` |
| 功能分支 | `feature/auth-doc-pipeline` |
| 当前主责 | `陈景标` |
| 仓库 | `https://github.com/gagachen51/smart_system.git` |
| 依据基线 | `系统概要设计说明书.md` v1.0；SRS v1.0 / V-13；`backend/app/models/`；`backend/app/schemas/dto.py` |
| 交付目标 | 一期 P0 的认证、课程权限、资料上传/处理中/处理失败/审核/整份下架（DT-04）闭环 |

---

## 1. 模块定位与专属分支信息

本任务负责系统的“入口与资料底座”：

- 本地账号登录、JWT 24h、角色与课程范围校验；
- 课程列表、课程成员关系（选课/授课）；
- 资料上传、`BackgroundTasks` 异步解析/语义分块/向量化、处理中/处理失败与重试；
- 教师审核通过/驳回、整份资料下架（ST-10）与 DT-04 事务；
- 为后续检索/问答提供 `documents`、`chunks` 与索引刷新事件。

**专属分支**：`feature/auth-doc-pipeline`（从 `main` 拉出，PR 合回 `main`）。

**关联 SRS 编号**：

| 类型 | 编号 |
|---|---|
| 功能需求 | FR-01、FR-02、FR-03、FR-21、FR-22、FR-23、FR-24、FR-45 |
| 业务规则 | BR-01、BR-08、BR-09、BR-11、BR-14（读取参数） |
| 权限规则 | PR-05、PR-06、PR-07、PR-08、PR-13（不实现）、PR-14 |
| 状态转换 | ST-01~ST-10、ST-13；DT-04 |
| 质量/验收 | NFR-04、NFR-09；AC-06、AC-07、AC-08、AC-11、AC-16 |

---

## 2. 前置基线与公共红线（严禁触碰）

1. **严禁修改已定稿需求文档**：`需求规格说明书.md`、`A-需求分析质量验证报告.md`、`B-AI智能体使用验证报告.md`、`attachments/` 只读。
2. **严禁修改 `prototype/`**：原型是需求验证证据，生产代码只放在 `backend/`、`web/`。
3. **严禁提交**：`*.db`、`*.db-wal`、`*.db-shm`、`data/chroma/`、`storage/documents/` 下真实文件、`.env`、任何真实 `LLM_API_KEY`。
4. **不开发 P2**：信用分、申诉、双重 3 次封禁、评价/低分关注、抽检、多版本精确下架过滤不实现。
5. **审计与通知统一接口**：只能调用 `AuditService.write()` 与 `NotificationPort`；P0 的 `NotificationPort` 是空适配器，只写事件日志，**不得 `INSERT notifications`**。
6. **不改表结构**：`backend/app/models/` 的 11 张核心表字段由 `TASK-04` 统一维护；本任务如需新增字段，先提交契约变更说明，不得自行迁移。
7. **跨模块写边界**：`qa_records`、`corrections`、`qa_citations` 只允许在 `DocumentService.offline()` 的 DT-04 事务中做“关闭纠错/恢复问答”的窄更新；其他场景只读。

---

## 3. 负责的文件目录与数据库表边界

### 3.1 需要新建/修改的代码

```text
backend/app/api/auth.py                 # 登录、/me
backend/app/api/courses.py              # 课程列表、课程成员
backend/app/api/admin_users.py          # 用户/角色（FR-02）
backend/app/api/documents.py            # 上传、详情、切片、重试、审核、下架
backend/app/core/security.py            # bcrypt、JWT 签发/校验、当前用户依赖
backend/app/services/auth_service.py
backend/app/services/course_service.py
backend/app/services/document_service.py
backend/app/repositories/users.py
backend/app/repositories/courses.py
backend/app/repositories/documents.py
backend/app/repositories/chunks.py
backend/app/integrations/parser.py      # PyMuPDF / python-docx
backend/app/integrations/storage.py     # storage/documents/<doc_id>/
backend/tests/test_auth.py
backend/tests/test_documents.py
backend/tests/test_offline_dt04.py
```

> **共享协议只导入、不重定义**：`backend/app/services/ports.py` 已在 `main` 冻结，直接 `from app.services.ports import RetrievalIndexPort, AuditPort, NotificationPort`；本任务不得在该文件中重新定义或修改签名。
>
> **Embedding 只调用、不重复实现**：`backend/app/integrations/embedding.py` 的 `get_embedding_vector()` 已在 `main` 提供；无真实 `LLM_API_KEY` 或仍是占位符时自动回退 64 维确定性本地向量，种子 `seed.py` 也使用同一函数（`force_local=True`）。

**接口实现依赖**（由其他任务提供，不重复实现）：

- `TASK-02`：`backend/app/integrations/chroma.py`、`bm25.py`，实现 `RetrievalIndexPort` 的 `upsert_document`、`delete_document`、`invalidate_bm25(course_id)`。
- `TASK-04`：`AuditService.write()`、`NotificationPort` 空适配器、`system_params` 读取。

### 3.2 数据库表边界

| 表 | 权限 | 说明 |
|---|---|---|
| `users` | 读写 | 登录校验、角色、配额字段只读（配额由 TASK-02 原子扣减） |
| `courses` | 读 | 课程可见范围 |
| `course_members` | 读 | 选课/授课关系 |
| `documents` | 读写 | 上传、状态机、处理阶段、失败信息、审核/下架 |
| `chunks` | 读写 | 解析/分块写入；纠错版本修订由 TASK-02 负责 |
| `qa_records` | 只读 + DT-04 窄写 | 下架时恢复 `correcting → answered` |
| `corrections` | 只读 + DT-04 窄写 | 下架时 `pending → closed` |
| `qa_citations` | 只读 | 下架时关联纠错单定位 |
| `audit_logs` | 写（经 `AuditService`） | 上传/审核/驳回/下架/重试 |
| `system_params` | 只读 | 读取 `review_remind_hours` 等 |

---

## 4. 负责接口契约详单（API Specification）

统一前缀 `/api/v1`；除登录外均需 `Authorization: Bearer <JWT>`。
错误信封统一为：

```json
{"error":{"code":"OFFLINE_REASON_REQUIRED","message":"下架必须填写原因","rule":"BR-09","request_id":"req-..."}}
```

### 4.1 登录

```http
POST /api/v1/auth/login
Content-Type: application/json

{"account":"S2023001","password":"Passw0rd!"}
```

```json
{
  "access_token": "eyJ...",
  "token_type": "bearer",
  "expires_in": 86400,
  "user": {"id": 4, "account": "S2023001", "display_name": "张小明", "role": "student"}
}
```

- 权限：公开。
- 错误：`401 AUTH_INVALID_CREDENTIALS`、`401 AUTH_TOKEN_EXPIRED`、`422 VALIDATION_ERROR`。

### 4.2 当前用户

```http
GET /api/v1/me
Authorization: Bearer <JWT>
```

```json
{"id":4,"account":"S2023001","display_name":"张小明","role":"student","course_ids":["C001","C002"]}
```

- 权限：全部登录用户。
- 错误：`401 AUTH_TOKEN_EXPIRED`。

### 4.3 课程列表

```http
GET /api/v1/courses
Authorization: Bearer <JWT>
```

```json
{"items":[{"id":1,"code":"C001","name":"软件工程","term":"2026-2027-1","visibility":"enrolled","role":"student"}]}
```

- 权限：学生只看到已选/公开课程；教师只看到所授课程；管理员看到全部。
- 错误：`403 COURSE_SCOPE_DENIED`（越权查询）。

### 4.4 用户与角色（管理员）

```http
GET /api/v1/admin/users
PATCH /api/v1/admin/users/{user_id}/role
Content-Type: application/json

{"role":"teacher"}
```

```json
{"id":2,"account":"T7001","display_name":"陈老师","role":"teacher","status":"active"}
```

- 权限：仅 `sysadmin`（PR-14）。
- 错误：`403 FORBIDDEN`、`404 NOT_FOUND`、`422 VALIDATION_ERROR`。

### 4.5 资料列表 / 详情 / 切片

```http
GET /api/v1/courses/{course_id}/documents
GET /api/v1/documents/{document_id}
GET /api/v1/documents/{document_id}/chunks
```

```json
{
  "id": 3,
  "course_id": 1,
  "title": "软件工程-第4章-总体设计",
  "doc_type": "课件",
  "chapter": "第 4 章",
  "version": 1,
  "status": "pending_review",
  "processing_stage": null,
  "failure_stage": null,
  "error_message": null
}
```

- 权限：学生可看已发布资料摘要；教师看所授课程全部；管理员只读。
- 错误：`403 COURSE_SCOPE_DENIED`、`403 FORBIDDEN`、`404 NOT_FOUND`。

### 4.6 上传资料

```http
POST /api/v1/courses/{course_id}/documents
Content-Type: multipart/form-data

file=<PDF/DOCX/MD/TXT>
title=软件工程-第6章-项目管理
doc_type=课件
chapter=第 6 章
```

```json
{"document_id":8,"status":"uploaded","message":"已受理，进入处理流水线"}
```

- 权限：本课程教师（PR-05）。
- 限制：单文件 ≤ 50MB；类型 PDF/DOCX/MD/TXT。
- 行为：保存文件、写 `documents(status=uploaded)`、写审计、`BackgroundTasks.add_task(run_pipeline, doc_id)`，立即返回 202。
- 错误：`403 FORBIDDEN`、`403 COURSE_SCOPE_DENIED`、`422 VALIDATION_ERROR`。

### 4.7 重试处理失败

```http
POST /api/v1/documents/{document_id}/retry
```

```json
{"document_id":8,"status":"processing","retry_count":1}
```

- 权限：本课程教师（PR-05）。
- 条件：仅 `status=process_failed`。
- 错误：`409 DOC_STATUS_CONFLICT`、`403 FORBIDDEN`。

### 4.8 审核通过 / 驳回

```http
POST /api/v1/documents/{document_id}/review
Content-Type: application/json

{"decision":"pass"}
```

```json
{"document_id":3,"status":"published","reviewed_at":"2026-12-09T10:00:00+08:00"}
```

驳回：

```json
{"decision":"reject","reason":"第 3 节内容与教材口径不一致，请修订后重传"}
```

- 权限：本课程教师（PR-06）。
- 条件：仅 `status=pending_review`；驳回理由必填。
- 错误：`409 DOC_STATUS_CONFLICT`、`422 VALIDATION_ERROR`、`403 FORBIDDEN`。
- 发布后：写审计、通知（`NotificationPort`）、调用 `RetrievalIndexPort.upsert_document(document_id)`、`invalidate_bm25(course_id)`。

### 4.9 整份资料下架（DT-04）

```http
POST /api/v1/documents/{document_id}/offline
Content-Type: application/json

{"reason":"课件内容与最新教材不一致"}
```

```json
{
  "document_id":1,
  "status":"offline",
  "closed_corrections":1,
  "audit_id":42
}
```

- 权限：本课程教师（PR-07）；原因必填。
- 条件：仅 `status=published`。
- 错误：`422 OFFLINE_REASON_REQUIRED`、`409 DOC_STATUS_CONFLICT`、`403 FORBIDDEN`。
- 事务后：删除 Chroma 中该 `doc_id` 向量；`invalidate_bm25(course_id)`。

---

## 5. 核心业务逻辑与实现约束（Sprint 1~3）

### 5.1 认证与权限

- 单 JWT：HS256，24h，载荷 `sub=user_id`、`role`、`exp`；不建 `refresh_tokens` 表。
- 密码：`bcrypt` 校验 `users.password_hash`；登录失败统一 `AUTH_INVALID_CREDENTIALS`，不泄露账号是否存在。
- 课程范围：学生以 `course_members.relation=student` 或 `courses.visibility=public` 判断；教师以 `relation=teacher` 判断；管理员全量。
- 所有权限校验在服务端逐请求执行；拒绝路径**不产生业务数据变化**（ST-13/ST-22 口径）。

### 5.2 上传与异步流水线（处理中/处理失败）

1. `POST /documents` 保存文件到 `storage/documents/<doc_id>/`，插入 `documents(status=uploaded)`；返回 202。
2. `BackgroundTasks` 执行 `run_pipeline(doc_id)`：
   - `ST-01`：`status=processing`、`processing_stage=parsing`、`processing_started_at=now`；
   - `ST-02`：解析文本 → 语义分块（500~800 字、重叠 50，优先标题/段落/代码块/公式边界）→ 写 `chunks`；
   - `ST-05`：调用 Embedding（或 `RetrievalIndexPort`）→ `status=pending_review`、`processing_stage=null`；
   - `ST-03/ST-06`：异常 → `status=process_failed`、`failure_stage=parsing/embedding`、`error_message`。
3. `retry`：仅 `process_failed`；按 `failure_stage` 从解析或向量化恢复；重试前清理该资料旧 `chunks` 与索引，避免重复。
4. **Embedding 本地回退**：调用 `backend/app/integrations/embedding.py` 的 `get_embedding_vector(text)`。当 `LLM_API_KEY` 未配置、为空或仍是 `.env.example` 占位符（如 `your_api_key_here`）时，自动返回 64 维确定性本地伪向量，与 `seed.py` 的 Chroma 维度一致；真实 Key 调用失败时也回退本地，保证 CI/本地单测不因外网或 Key 缺失卡死。
5. **启动超时恢复**：应用启动时扫描 `status=processing AND processing_started_at < now-10min`，置为 `process_failed`，`error_message='worker interrupted'`，教师可重试。
6. **幂等**：同一 `doc_id` 行锁；非 `uploaded/process_failed` 的重复触发直接返回当前状态。

### 5.3 语义分块

- PDF：`PyMuPDF` 提取；DOCX：`python-docx`；MD/TXT：按标题/空行/代码围栏。
- 目标单块 500~800 字、重叠 50；优先标题、空行、句末（。！？；）、代码围栏、公式块边界；无边界才按上限兜底。
- 写入 `chunks`：`id/doc_id/seq/chapter/loc/text/text_len/version=1/vector_ref`。

### 5.4 DT-04 整份资料下架事务锁

必须使用资料级事务（SQLite `BEGIN IMMEDIATE` / MySQL `SELECT ... FOR UPDATE`）：

```text
1. SELECT documents FOR UPDATE；校验 status=published、原因为空则 422
2. UPDATE documents SET status='offline', offline_reason=?, updated_at=now
3. 通过 qa_citations.doc_id 找仍为 correcting 的 qa_records
4. UPDATE qa_records SET status='answered'
5. UPDATE corrections SET status='closed', closed_reason='document_offline'
6. INSERT audit_logs（before/after、原因、操作人）
7. NotificationPort.notify_offline(...)  # P0 空适配器，仅事件日志
COMMIT
事务后：RetrievalIndexPort.delete_document(doc_id)
        RetrievalIndexPort.invalidate_bm25(course_id)
```

**硬性约束**：

- 下架优先于纠错采纳：同一资料已下架时，TASK-02 的 `CorrectionService.accept` 必须拒绝，且禁止 `chunk.version + 1`。
- 不得写 `notifications` 表；P0 只写事件日志/审计。
- 不允许按 Chunk 下架；必须整份 Document。
- 下架不删除历史 `qa_records`/`qa_citations`，历史引用保留并由前端标注“片段已下架”。

### 5.5 Sprint 拆分

| Sprint | 本任务范围 | 验收 |
|---|---|---|
| Sprint 1（D1~D4） | 登录/`me`/课程列表、上传骨架、`processing/process_failed` 状态、审核/下架接口骨架 | 登录成功；上传返回 202；教师能看到处理中/失败并重试 |
| Sprint 2（D5~D9） | 真实 PDF/DOCX 解析、语义分块、审核发布、DT-04 事务、审计接入 | 上传→待审核→发布可检索；下架关闭纠错并禁止版本 +1 |
| Sprint 3（D10~D14） | 启动超时恢复、权限/状态回归、分块质量抽查、性能与日志 | pytest 全绿；无越权数据变化；处理失败可恢复 |

---

## 6. 一键复制给 AI Agent 的执行提示词（Prompt Template）

```text
你是小组 25 的后端工程师，负责 TASK-01，分支 feature/auth-doc-pipeline。
仓库：https://github.com/gagachen51/smart_system.git
工作区：C:\Users\Duck\Desktop\专业

先阅读：
- 系统概要设计说明书.md 第 3.2/3.3/3.7/4.3/5.2/6.2 节
- docs/TEAM_WORKFLOW.md
- backend/app/models/（11 张表）与 backend/app/schemas/dto.py
- backend/app/db.py、backend/scripts/seed.py

任务：实现认证鉴权、课程权限、资料上传/处理中/处理失败、审核/驳回、整份下架（DT-04）。

必须遵守：
1) 单 JWT 24h，不建 refresh_tokens；bcrypt 校验密码；
2) 上传后用 FastAPI BackgroundTasks 执行解析/语义分块/向量化；只暴露 uploaded/processing/process_failed/pending_review/rejected/published/offline；
3) 审核/驳回/下架以整份 documents 为粒度；下架同事务关闭 correcting 的 corrections、qa 恢复 answered、禁止 chunk.version+1；
4) 通知只调用 NotificationPort 空适配器，不写 notifications 表；审计只调用 AuditService.write；
5) SQLite 连接必须 WAL + busy_timeout=5000；发布/下架后调用 RetrievalIndexPort.invalidate_bm25(course_id)；
6) 从 backend/app/services/ports.py 导入 RetrievalIndexPort/AuditPort/NotificationPort，禁止重定义同名协议；
7) Embedding 调用 backend/app/integrations/embedding.py 的 get_embedding_vector；无真实 LLM_API_KEY 时自动本地回退；
8) 不修改需求文档、attachments/、prototype/；不提交 .db/chroma/.env/真实 Key；不开发 P2。

交付：
- backend/app/api/auth.py、courses.py、admin_users.py、documents.py
- backend/app/core/security.py
- backend/app/services/auth_service.py、course_service.py、document_service.py
- backend/app/repositories/users.py、courses.py、documents.py、chunks.py
- backend/app/integrations/parser.py、storage.py
- backend/tests/test_auth.py、test_documents.py、test_offline_dt04.py
- 路由与 Pydantic DTO 完成后，由 FastAPI 自动生成 /openapi.json 契约；禁止手工修改 docs/api/openapi.yaml

完成后：
- 运行 python backend/scripts/seed.py
- 运行 pytest backend/tests -q（或说明无测试）
- 报告修改文件、测试结果、未完成项、与 TASK-02/TASK-04 的接口依赖。
```

---

## 7. Git 分支开发、本地测试与 PR 规范

```bash
# 1) 克隆并进入仓库
git clone https://github.com/gagachen51/smart_system.git
cd smart_system

# 2) 切到功能分支
git checkout main
git pull --ff-only origin main
git checkout feature/auth-doc-pipeline
git rebase main

# 3) 初始化数据
python -m pip install -r backend/requirements.txt
python backend/scripts/seed.py

# 4) 开发后本地验证
python -m compileall -q backend
pytest backend/tests -q

# 5) 提交与推送
git status
git add backend/app backend/tests
git commit -m "feat(auth-doc): implement auth, course scope, document pipeline and DT-04 offline"
git push origin feature/auth-doc-pipeline

# 6) GitHub 发起 PR
# base: main  <- compare: feature/auth-doc-pipeline
# 描述中关联 FR-01/02/03/21/22/23/24/45、BR-09、ST-01~ST-10、DT-04
# 至少 1 名非作者 Review；CI 通过后 Squash merge
```

PR 检查：未改需求文档/附件/prototype；未提交 `.db`/`chroma`/`.env`；未开发 P2；审计/通知走统一接口；测试通过。
