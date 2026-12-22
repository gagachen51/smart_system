# TASK-01 认证越权复核 + 课程资料异步入库与 DT-04 下架事务

## 1. 模块目标、专属分支与仓库信息

| 项 | 内容 |
|---|---|
| 任务编号 | `TASK-01` |
| 功能分支 | `feature/auth-doc-pipeline`（从最新 `main` 重切） |
| 当前主责 | 陈景标 |
| 仓库 | `https://github.com/gagachen51/smart_system.git` |
| 开发基线 | `main`（`4e533fa` + Phase 0 冻结提交）；`docs/ADR-001-baseline-alignment.md` |
| 关联需求/规则 | `FR-01`、`FR-05`、`PR-04`、`PR-05`、`BR-11`、`BR-13`、`BR-14`、`BR-18`、`ST-02`、`DT-04`、`NFR-04`、`NFR-05` |
| 本期解决的体检问题 | `P0-3` 认证基线复核与补测；`P0-4` 资料 202 异步流转与 DT-04 闭环；`P1-1` 原因校验 `BR-18` 防回归；`P0-1` 旧分支重切后的任务落地 |

**模块目标**：在不改变 `main` 已验证底座（`pbkdf2_sha256` + Cookie/CSRF、`/api` 前缀）的前提下，完成课程资料“上传 202 → 后台处理 → 待审核/处理失败”异步流水线、启动超时恢复、失败重试清理旧切片、`BR-18` 统一校验、DT-04 整份下架事务联动、以及无真实 API Key 时的确定性本地 Embedding 回退辅助函数；同时为认证与越权链路补齐独立回归测试。

## 2. 独占可改文件清单（Writable）

只允许修改或新增以下文件；其它文件一律视为只读。

| 路径 | 操作 | 说明 |
|---|---|---|
| `src/smart_system/app/domain/engine/documents.py` | 修改 | 资料上传/重试/审核/下架用例、异步状态与 DT-04 编排 |
| `src/smart_system/app/domain/content.py` | 修改 | `Document` 增加 `processing_stage`、`failure_stage`、`processing_started_at` 字段（可空/默认值）；如需要可补状态常量 |
| `src/smart_system/app/storage/content_repository.py` | 修改 | 资料/切片读写与异步字段更新；**不要修改 `insert_qa_record` 之外的问答方法语义，不要改 TASK-02 需要的纠错/检索方法** |
| `src/smart_system/app/api/routes/documents.py` | 修改 | 上传返回 `202` + `BackgroundTasks`；下架事务提交后索引清理；详情/列表/重试/审核保持兼容 |
| `src/smart_system/app/service/startup.py` | 修改 | 实现应用启动超时 `processing` 资料恢复（Phase 0 已提供调用入口） |
| `src/smart_system/app/integrations/embedding.py` | 新增 | 无真实 API Key 的确定性本地 Embedding 回退辅助函数 |
| `tests/test_task01_auth_access.py` | 新增 | 认证、Cookie/CSRF、首登改密、`BR-11`/`PR-04` 越权无副作用测试 |
| `tests/test_task01_documents_pipeline.py` | 新增 | 202 异步流转、状态机、启动恢复、重试清理、`BR-18` 测试 |
| `tests/test_task01_dt04.py` | 新增 | DT-04 下架事务、纠错关闭桩、审计/通知调用、提交后索引清理测试 |
| `tests/test_documents_api.py` | 修改（仅必要处） | 上传语义由 `201` 改为 `202` 后同步既有断言；不得删除既有覆盖 |

> 新增测试文件名必须使用 `test_task01_*.py`，避免与其它任务冲突。

## 3. 禁止触碰文件清单（Do-Not-Touch）

### 3.1 其他任务的独占文件
- TASK-02：`src/smart_system/app/domain/engine/qa.py`、`src/smart_system/app/api/routes/qa.py`、`src/smart_system/app/api/routes/corrections.py`、`src/smart_system/app/storage/qa_engine_repository.py`、`src/smart_system/app/integrations/retrieval.py`、`src/smart_system/app/domain/qa_models.py`、`tests/test_task02_*`、`tests/test_qa_api.py`。
- TASK-03：`src/smart_system/core/web/core.js`、`src/smart_system/app/web/**`、`tests/frontend*.test.cjs`、`tests/support/frontend_harness.cjs`、`tests/test_task03_*`。
- TASK-04：`scripts/seed_demo.py`、`src/smart_system/app/api/routes/faqs.py`、`src/smart_system/app/api/routes/platform_ops.py`、`src/smart_system/app/domain/platform_ops.py`、`src/smart_system/app/storage/platform_repository.py`、`scripts/evaluate.py`、`Dockerfile`、`docker-compose.yml`、`.dockerignore`、`tests/test_task04_*`、`tests/test_seed_demo.py`。

### 3.2 Phase 0 已冻结共享文件
- `src/smart_system/app/domain/ports.py`
- `src/smart_system/app/storage/migrations.py`
- `src/smart_system/app/service/container.py`
- `src/smart_system/app/api/app.py`
- `src/smart_system/app/api/schemas_content.py`
- `src/smart_system/app/domain/rules.py`（常量与 `PARAM_DEFAULTS` 默认值不可改）
- `src/smart_system/core/http/app.py`、`src/smart_system/core/config.py`
- `.github/workflows/ci.yml`、`.env.example`
- `tests/test_migrations_audit.py`
- `docs/ADR-001-baseline-alignment.md`、`docs/tasks/TASK-*.md`

`src/smart_system/core/auth/**`、`src/smart_system/core/security.py` 仅只读复核；如发现缺陷，先提协调 PR，不在本分支直接修改。

### 3.3 只读归档（任何分支均不得修改/移动/删除）
- `需求规格说明书.md`、`A-需求分析质量验证报告.md`、`B-AI智能体使用验证报告.md`
- `attachments/`、`prototype/`（含 `prototype/tests/`）

### 3.4 严禁提交与 P2 红线
- 严禁提交 `*.db`、`*.db-wal`、`*.db-shm`、`data/chroma/`、`storage/documents/` 下真实文件、真实 `.env`、任何真实 API Key。
- 严禁实现或新增 P2：信用分、申诉、双重封禁、学生评价/低分关注、抽检、多版本精确下架过滤；不得创建/使用 `notifications`、`feedbacks` 表。

## 4. 已冻结的跨模块契约与调用方式

> **规则编号收口（详见 ADR §3）**：本任务中 `BR-14` 仅用于资料上传字段校验、`BR-18` 仅用于驳回/下架原因必填（对应旧 `BR-09` 原因口径）、`DT-04` 用于下架/纠错并发；`BR-22`（原旧 `BR-14`）、`BR-23`（原旧 `BR-03`）、`BR-24`（原旧 `BR-04`）由 TASK-02/04 使用。

### 4.1 端口签名（`src/smart_system/app/domain/ports.py`）

```python
class RetrievalIndexPort(Protocol):
    def upsert_document(self, doc_id: int, chunks: list[dict]) -> None: ...
    def delete_document(self, doc_id: int) -> None: ...
    def invalidate_bm25(self, course_id: int) -> None: ...

class AuditPort(Protocol):
    def write(
        self, *, actor_id: str, actor_role: str, action: str, target_type: str,
        target_id: str, result: str = "success",
        details: dict[str, Any] | None = None,
        before: dict[str, Any] | None = None,
        after: dict[str, Any] | None = None,
        ip: str = "", now: datetime | None = None,
        clock: Clock | None = None, event_id: str | None = None,
    ) -> str: ...

class NotificationPort(Protocol):
    def notify_offline(self, user_id: int, content: str) -> None: ...
    def notify_correction(self, user_id: int, content: str) -> None: ...

class CorrectionClosePort(Protocol):
    def close_by_document_offline(self, conn_or_ctx: Any, doc_id: int, actor: Any) -> int: ...
```

`FaqReadPort.match_enabled_faq(course_id: int, question: str) -> dict | None` 由 TASK-02/TASK-04 使用，本任务不直接调用。

### 4.2 容器插槽与引擎访问名（`app/service/container.py` 已装配）

- `context.retrieval_index` → 默认 `NullRetrievalIndexAdapter`
- `context.notifications` → 默认 `NullNotificationAdapter`
- `context.faq_reader` → 默认 `NullFaqReadAdapter`
- `context.correction_closer` → 默认 `NullCorrectionCloseAdapter`
- 引擎构造时已把四个插槽注入：`self.retrieval_index`、`self.notifications`、`self.faq_reader`、`self.correction_closer`；`self.audit` 是 `core.audit.AuditWriter`（已满足 `AuditPort`），**禁止直接 `INSERT INTO audit_logs`**。
- `AppContext.initialize()` 会调用 `app/service/startup.py: recover_interrupted_documents(context)`，这是启动恢复唯一入口，不要改 `core/runtime/container.py`。

### 4.3 会话、CSRF 与错误信封

- 登录：`POST /api/auth/login` 设置 HttpOnly 会话 Cookie 与可读 CSRF Cookie；响应 `data` 包含 `user`、`csrf_token`、`expires_in=28800`。
- 写请求：`POST/PUT/PATCH/DELETE /api/**`（除 `/api/auth/login`）必须同时携带 Cookie 与请求头 `X-CSRF-Token`，缺失/不匹配返回 `403` `{"ok":false,"error":{"code":"CSRF_FAILED",...}}`。
- 成功：`{"ok": true, "data": ..., "message": "..."}`。
- 失败：`{"ok": false, "error": {"code": "...", "message": "...", "rule": "...", "details": ...}}`。
- 常见错误：`401 UNAUTHENTICATED`、`403 PASSWORD_CHANGE_REQUIRED`/`CSRF_FAILED`/`FORBIDDEN`（`rule="PR-04"`/`"PR-05"`/`"BR-11"`）、`404 NOT_FOUND`、`409 CONFLICT`（`rule="ST-02"`）、`422 VALIDATION_ERROR`（原因类 `rule="BR-18"`）。

### 4.4 已冻结数据模型（`app` v3）

- `documents` 新增（Phase 0 已迁移）：`processing_stage TEXT NOT NULL DEFAULT ''`、`failure_stage TEXT NOT NULL DEFAULT ''`、`processing_started_at TEXT`。
- `chunks` 新增：`version INTEGER NOT NULL DEFAULT 1`。
- `corrections` 表：`id, qa_id, course_id, submitter_id, err_type, note, status(pending/accepted/rejected/closed), closed_reason, reviewer_id, review_note, created_at, reviewed_at`（TASK-02 负责写入/关闭，本任务通过 `CorrectionClosePort` 调用）。
- `qa_records` 新增：`status`（`answered`/`refused`/`correcting`，默认 `answered`）、`source`、`unanswered_disposition`、`degraded`、`rewritten_query`、`first_token_ms`、`total_ms`、`revised`。
- `account_profiles` 新增：`quota_date TEXT`、`quota_used INTEGER NOT NULL DEFAULT 0`。
- `system_params` 白名单默认值（与 `rules.PARAM_DEFAULTS` 一致）：`sim_threshold=0.34`、`top_k=5`、`daily_quota=20`、`question_max_len=500`、`hybrid_vector_weight=0.6`、`hybrid_bm25_weight=0.4`、`correction_window_days=7`、`chunk_size=600`、`chunk_min=50`、`chunk_overlap=50`。

## 5. 需要实现的接口/页面/功能详单

### 5.1 认证与越权复核（补测为主，不改已验证核心）
- 复核 `pbkdf2_sha256` 哈希（`core/security.py`）、Cookie 属性（`HttpOnly`、`SameSite=Lax`）、`expires_in=28800`、首登改密前业务接口 `403 PASSWORD_CHANGE_REQUIRED`、改密后旧会话失效。
- 补测学生/教师越权：访问 `/api/accounts`、创建课程、审核/下架资料、访问未选课程资料、名册管理等返回 `403`（`PR-04`/`PR-05`/`BR-11`），且请求前后 `core_accounts`、`courses`、`course_members`、`documents`、`audit_logs` 行数不变。
- 补测无 CSRF 头的写请求返回 `403 CSRF_FAILED`。

### 5.2 资料上传：`POST /api/courses/{course_id}/documents`
- 权限：管理员或本课程授课教师（`require_manager`），越权 `403`（`PR-04`/`PR-05`）。
- 请求体保持不变：`{"title": "标题", "doc_type": "md", "content": "正文"}`（`md`/`txt`，标题 1~120 字，正文 1~100000 字，`BR-14`）。
- **改为异步**：保存资料并返回 `202 Accepted`，初始状态 `uploaded`，`processing_stage="queued"`，后台任务使用 `BackgroundTasks` 执行处理。
- 响应示例：

```http
HTTP/1.1 202 Accepted
Content-Type: application/json

{
  "ok": true,
  "data": {
    "id": 12,
    "course_id": 1,
    "title": "需求分析讲义",
    "doc_type": "md",
    "status": "uploaded",
    "processing_stage": "queued",
    "failure_stage": "",
    "processing_started_at": null,
    "chunk_count": 0,
    "char_count": 42,
    "uploader_id": "t1",
    "reason": "",
    "retention_until": "2027-06-20 12:00:00",
    "created_at": "2026-12-22 12:00:00",
    "updated_at": "2026-12-22 12:00:00",
    "published_at": null
  },
  "message": "Document accepted"
}
```

- 后台处理：新开事务将状态从 `uploaded` 置为 `processing` 并写 `processing_stage="chunking"`、`processing_started_at=now`；按 `chunk_size`/`chunk_min`/`chunk_overlap`（`system_params` 优先，缺失回退 `rules` 默认）切分并写入 `chunks`（`version=1`）；成功置 `pending_review`、`processing_stage="done"`、`failure_stage=""`；切分失败置 `process_failed`、`failure_stage` 标明阶段并记录 `reason`。
- 处理过程中的状态更新使用条件更新（如 `WHERE id=? AND status='processing'`），防止重复执行/并发覆盖。
- 启动恢复：`app/service/startup.py: recover_interrupted_documents(context)` 查询 `documents.status='processing'` 且 `processing_started_at` 超过超时阈值（建议 10 分钟）的记录，安全转为 `process_failed`（`failure_stage="timeout"`）并写审计，返回 `{"recovered": n}`；不得删除用户已上传内容。

### 5.3 重试：`POST /api/documents/{document_id}/retry`
- 仅 `process_failed` 可重试，其它状态 `409` `rule="ST-02"`。
- 重试前先清理该资料旧 `chunks`（在同一事务内 `DELETE FROM chunks WHERE document_id=?`），再按当前参数重新切分。
- 重试仍无法切分：返回 `422` `code="PROCESS_FAILED"` `rule="BR-14"`，保持 `process_failed`，写失败审计（保留既有语义）。
- 成功：回到 `pending_review`，写审计；保持现有测试兼容。

### 5.4 审核与下架（`BR-18`、DT-04）
- `POST /api/documents/{document_id}/review`：`approve`/`reject`，仅 `pending_review`；`reject` 原因必填、纯空白、超过 200 字统一 `422` 且 `error.rule="BR-18"`。
- `POST /api/documents/{document_id}/offline`：仅 `published` 可下架；原因缺失/空白/超过 200 字统一 `422` 且 `error.rule="BR-18"`（Phase 0 已将 `schemas_content.py` 改为宽校验，本任务补测试并确认引擎返回；**不要改 Phase 0 已冻结的 schema/规则文件**）。
- **DT-04 下架事务**（在 `write_engine` 的 `BEGIN IMMEDIATE` 写事务内完成）：
  1. 校验权限与状态、原因；
  2. 更新 `documents.status='offline'`、`reason`、`updated_at`；
  3. 调用 `closed = self.correction_closer.close_by_document_offline(self.repository.connection, document.id, profile)`（`profile` 为 `AccountProfile`，同一连接参与事务；真实实现由 TASK-02 提供，P0 为 Null 返回 0）；要求其关闭关联 `pending` 纠错单并恢复对应 `qa_records.status='answered'`；
  4. 调用 `self.audit.write(actor_id=..., actor_role=..., action="document.offline", target_type="document", target_id=str(document.id), details={"reason": cleaned_reason, "closed_corrections": closed}, before=..., after=..., ip=ip, now=timestamp)`；
  5. 调用 `self.notifications.notify_offline(user_id, content)`（按冻结签名传 `int`；当前账号 ID 为字符串时，可稳定映射为整数（数字字符串直接转 int，否则传 0），内容如 `资料《标题》已下架`；Null 适配器只记录日志，不得写数据库表）；
  6. **事务提交后**调用 `self.retrieval_index.delete_document(document.id)` 与 `self.retrieval_index.invalidate_bm25(document.course_id)`（可用提交后回调/独立清理步骤实现；禁止在事务提交前删除索引）。
- 不得直接写 `audit_logs`，不得创建/写入 `notifications` 表。

### 5.5 确定性本地 Embedding 回退辅助（`app/integrations/embedding.py` 新增）
提供离线可运行函数（无网络、无真实 `LLM_API_KEY` 时确定性输出）：

```python
EMBEDDING_DIM = 64

def has_real_llm_key() -> bool: ...
def deterministic_embedding(text: str, dim: int = EMBEDDING_DIM) -> list[float]: ...
def get_embedding_vector(text: str, force_local: bool = False) -> list[float]: ...
```

- 空值/占位符 Key（如 `your_api_key_here`、`changeme`、`replace_me` 等）视为无真实 Key，直接走本地确定性向量。
- 有真实 Key 时可选尝试 OpenAI-compatible `/embeddings`（标准库 `urllib`，超时 ≤ 8s），失败或维度不一致自动回退本地向量；测试必须 `force_local=True` 或移除 Key，禁止真实网络调用。
- 本地向量：SHA-256 派生 64 维并做 L2 归一化，同一文本结果完全一致且非全零。

## 6. 边界条件与实现约束

- **并发锁**：所有写事务走现有 `Database.transaction(write=True)`（`BEGIN IMMEDIATE`）；后台任务不能复用请求线程的连接，必须新开 `ctx.engine(write=True)` 或独立事务；状态更新带条件避免覆盖。
- **幂等性**：重复启动恢复不重复写失败审计/不覆盖已发布资料；重试先清理旧切片；重复下架返回 `409 ST-02`。
- **回退机制**：`retrieval_index`/`correction_closer`/`notifications` 默认 Null 实现必须允许单分支测试通过；若真实适配器未合入，接口仍可用并记录日志。
- **不阻塞其他分支**：只改 Writable 清单；自测使用 `tmp_path` 隔离数据库与 `TestClient`；不要启动真实端口、不要依赖外网、不要提交脏文件。
- **时间与审计**：沿用现有 `datetime.now()` / 注入 `Clock` 口径；审计写入与业务更新保持同一事务。
- **状态机**：`uploaded → processing → pending_review / process_failed`；`process_failed → retry → pending_review / process_failed`；`pending_review → published | rejected`；`published → offline`；非法跃迁 `409 rule="ST-02"`。
- **兼容性**：既有认证 Cookie 名、CSRF 头、错误信封、文档字段名不可变；新增字段可空/带默认值。

## 7. 一键复制给 Agent 的执行提示词模板

```text
你是 TASK-01 的实现 Agent，仓库在 C:\Users\Duck\.zcode\workspace\b853d3f3-9464-412a-841c-ef7625599933（分支 feature/auth-doc-pipeline）。

开工前依次阅读：
1. docs/ADR-001-baseline-alignment.md
2. docs/tasks/TASK-01-auth-doc-pipeline.md（本任务书）
3. src/smart_system/app/domain/ports.py
4. src/smart_system/app/storage/migrations.py
5. src/smart_system/app/service/container.py
6. src/smart_system/app/domain/engine/documents.py
7. src/smart_system/app/api/routes/documents.py
8. src/smart_system/app/api/schemas_content.py
9. src/smart_system/app/domain/rules.py
10. tests/test_documents_api.py 与 tests/test_auth_api.py

要求：
- 只允许修改任务书第 2 节 Writable 清单中的文件；禁止修改 Phase 0 冻结文件、其他任务文件、只读归档文档与 prototype/。
- 保留 pbkdf2_sha256 + Cookie/CSRF 与 /api 前缀，不要引入其它认证机制。
- 按任务书第 5、6 节实现：上传 202 + BackgroundTasks 异步状态机、启动超时恢复、重试清理旧切片、BR-18 统一 422 rule=BR-18、DT-04 下架事务联动 correction_closer/audit/notifications 与提交后 retrieval_index 清理、确定性本地 Embedding 回退。
- 不得实现任何 P2 功能，不得提交 .db/.env/真实 Key。
- 新增测试文件使用 tests/test_task01_*.py；必要时只更新 tests/test_documents_api.py 的上传状态断言。
- 完成后运行：
  python -m compileall -q src
  python -m pytest -q
  python -m pytest tests/test_task01_auth_access.py tests/test_task01_documents_pipeline.py tests/test_task01_dt04.py -q
  node --test tests/*.cjs
  node --test prototype/tests/*.cjs
  python -X utf8 scripts/verify_release.py
- 提交前 git status 确认无脏文件；只 commit 到 feature/auth-doc-pipeline；不要 push main。
- 在最终消息中列出改动文件、测试输出摘要、未解决问题。
```

## 8. 本地测试、Git 提交流程与 PR 验收清单

### 8.1 本地测试

```bash
python -m compileall -q src
python -m pytest -q
python -m pytest tests/test_task01_auth_access.py tests/test_task01_documents_pipeline.py tests/test_task01_dt04.py -q
node --test tests/*.cjs
node --test prototype/tests/*.cjs
python -X utf8 scripts/verify_release.py
```

要求：既有 59 条 pytest、8 条 Node、64 条原型测试全部通过；新增 `test_task01_*` 全部通过；`verify_release.py` 输出 `RESULT=PASSED`。

### 8.2 Git 提交流程

```bash
git fetch origin
git checkout main && git pull --ff-only origin main
git checkout -b feature/auth-doc-pipeline
# ... 仅修改 Writable 文件 ...
git status --short
git add src/smart_system/app/domain/engine/documents.py \
        src/smart_system/app/domain/content.py \
        src/smart_system/app/storage/content_repository.py \
        src/smart_system/app/api/routes/documents.py \
        src/smart_system/app/service/startup.py \
        src/smart_system/app/integrations/embedding.py \
        tests/test_task01_*.py tests/test_documents_api.py
git commit -m "feat(auth-doc): async ingestion, BR-18/DT-04 closure and embedding fallback"
git fetch origin
git rebase origin/main
python -m pytest -q
git push -u origin feature/auth-doc-pipeline
```

**禁止**：直接 push `main`；`git push --force`（除非协调 PR 明确要求）；提交 `*.db`、`*.db-wal`、`*.db-shm`、`data/chroma/`、`storage/documents/` 真实文件、`.env`、真实 API Key；修改只读归档与 Phase 0 冻结文件。

### 8.3 PR 描述模板

```markdown
## 变更摘要
- 上传改为 202 + BackgroundTasks：uploaded -> processing -> pending_review / process_failed
- 启动恢复超时 processing 资料
- 重试清理旧切片；BR-18 缺字段/空白/超长统一 422 rule=BR-18
- DT-04 下架事务：correction_closer + audit + notifications；提交后 retrieval_index 删除与 invalidate_bm25
- 新增确定性本地 Embedding 回退辅助

## 测试证据
- python -m compileall -q src: 通过
- python -m pytest -q: ____ passed
- tests/test_task01_*: ____ passed
- node --test tests/*.cjs: 8 passed
- node --test prototype/tests/*.cjs: 64 passed
- python -X utf8 scripts/verify_release.py: RESULT=____

## 风险与兼容性
- 上传响应状态 201 -> 202 的调用方适配说明：
- 共享契约未变更确认：
```

### 8.4 合并前自检清单

- [ ] 只修改了 Writable 文件；未触碰其他任务文件与 Phase 0 冻结文件。
- [ ] 未修改只读归档文档、`attachments/`、`prototype/`。
- [ ] 无 `*.db*`、`data/chroma/`、真实 `.env`/API Key、`storage/documents/` 真实文件进入提交。
- [ ] `git status` 干净；分支为 `feature/auth-doc-pipeline`。
- [ ] 全部测试与发布自检通过；新增测试覆盖 202 异步、启动恢复、DT-04、`BR-18`、越权无副作用。
- [ ] PR 描述包含真实测试输出与与 `main` 的同步/rebase 说明。
