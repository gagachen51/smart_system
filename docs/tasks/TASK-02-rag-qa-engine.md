# TASK-02 检索问答、POST SSE 流与纠错闭环

## 1. 模块目标、专属分支与仓库信息

| 项 | 内容 |
|---|---|
| 任务编号 | `TASK-02` |
| 功能分支 | `feature/rag-qa-engine`（从最新 `main` 重切） |
| 当前主责 | 沈家炜 |
| 仓库 | `https://github.com/gagachen51/smart_system.git` |
| 开发基线 | `main`（`4e533fa` + Phase 0 冻结提交）；`docs/ADR-001-baseline-alignment.md` |
| 关联需求/规则 | `FR-06`、`PR-04`、`PR-05`、`BR-11`、`BR-15`、`BR-16`、`BR-22`、`BR-23`、`BR-24`、`DT-04`、`NFR-05` |
| 本期解决的体检问题 | `P0-5` 检索阈值/SSE/配额/纠错闭环；`P1-3` `RetrievalIndexPort` 真实适配；`P0-1` 旧分支重切后的任务落地 |

**模块目标**：在冻结共享契约上实现检索问答闭环：`RetrievalIndexPort` 真实/可回退适配器（Chroma + BM25 可选，缺失重依赖时平滑回退）、仅检索 `published` 切片、融合排序与 `system_params` 阈值（边界 `>=` 作答）、`POST /api/courses/{course_id}/qa/stream` 严格 `references → delta → done` 事件流及前置 4xx 校验、LLM 失败降级 `degraded=true`、FAQ 命中免配额与原子配额扣减、纠错提交/列表/采纳/驳回与 `CorrectionClosePort`，并保证既有同步 `/api/courses/{course_id}/qa` 与历史接口兼容。

## 2. 独占可改文件清单（Writable）

| 路径 | 操作 | 说明 |
|---|---|---|
| `src/smart_system/app/domain/engine/qa.py` | 修改 | 检索、同步问答、流式问答编排、配额/FAQ/纠错读取逻辑 |
| `src/smart_system/app/api/routes/qa.py` | 修改 | `/search`、`/qa`、`/qa/history` 保持兼容；新增 `/courses/{course_id}/qa/stream` |
| `src/smart_system/app/api/routes/corrections.py` | 修改（填充） | 纠错提交、列表、审核（采纳/驳回）路由；Phase 0 已挂载空 router |
| `src/smart_system/app/domain/qa_models.py` | 新增 | 问答状态/来源常量、Correction 数据对象等 |
| `src/smart_system/app/storage/qa_engine_repository.py` | 新增 | `qa_records` 扩展字段更新、配额原子更新、`corrections` 读写、`CorrectionClosePort` 实现（独立文件，不改 `content_repository.py`） |
| `src/smart_system/app/integrations/retrieval.py` | 新增 | `RetrievalIndexPort` 适配器、可选 Chroma/BM25/jieba 导入与纯标准库回退、融合打分辅助 |
| `tests/test_task02_retrieval.py` | 新增 | published 过滤、融合排序、参数阈值（边界 `>=`）、回退一致性 |
| `tests/test_task02_qa_stream.py` | 新增 | SSE 顺序、前置 4xx、配额/Faq 免扣、降级、错误帧 |
| `tests/test_task02_corrections.py` | 新增 | 7 日窗口、本人限制、采纳/驳回、下架 409 且不递增版本 |
| `tests/test_qa_api.py` | 修改（仅必要处） | 保持既有快捷同步 `/qa` 行为兼容；如需补阈值/字段断言在此更新 |

> 所有新增测试文件名使用 `test_task02_*.py`；不要修改 `tests/test_documents_api.py`、`tests/test_seed_demo.py` 或前端测试。

## 3. 禁止触碰文件清单（Do-Not-Touch）

### 3.1 其他任务的独占文件
- TASK-01：`src/smart_system/app/domain/engine/documents.py`、`src/smart_system/app/domain/content.py`、`src/smart_system/app/storage/content_repository.py`、`src/smart_system/app/api/routes/documents.py`、`src/smart_system/app/service/startup.py`、`src/smart_system/app/integrations/embedding.py`、`tests/test_task01_*`、`tests/test_documents_api.py`、`tests/test_auth_api.py`。
- TASK-03：`src/smart_system/core/web/core.js`、`src/smart_system/app/web/**`、`tests/frontend*.test.cjs`、`tests/support/frontend_harness.cjs`、`tests/test_task03_*`。
- TASK-04：`scripts/seed_demo.py`、`src/smart_system/app/api/routes/faqs.py`、`src/smart_system/app/api/routes/platform_ops.py`、`src/smart_system/app/domain/platform_ops.py`、`src/smart_system/app/storage/platform_repository.py`、`scripts/evaluate.py`、`Dockerfile`、`docker-compose.yml`、`.dockerignore`、`tests/test_task04_*`、`tests/test_seed_demo.py`。

### 3.2 Phase 0 已冻结共享文件
- `src/smart_system/app/domain/ports.py`
- `src/smart_system/app/storage/migrations.py`
- `src/smart_system/app/service/container.py`
- `src/smart_system/app/api/app.py`
- `src/smart_system/app/api/schemas_content.py`
- `src/smart_system/app/domain/rules.py`（可读取 `PARAM_*` 与 `PARAM_DEFAULTS`，不可修改默认值/签名）
- `src/smart_system/core/http/app.py`、`src/smart_system/core/config.py`
- `.github/workflows/ci.yml`、`.env.example`
- `tests/test_migrations_audit.py`
- `docs/ADR-001-baseline-alignment.md`、`docs/tasks/TASK-*.md`

`src/smart_system/core/audit.py` 是唯一审计写入口，只读复用，不得新增任何直接 `INSERT INTO audit_logs`。

### 3.3 只读归档（任何分支均不得修改/移动/删除）
- `需求规格说明书.md`、`A-需求分析质量验证报告.md`、`B-AI智能体使用验证报告.md`
- `attachments/`、`prototype/`（含 `prototype/tests/`）

### 3.4 严禁提交与 P2 红线
- 严禁提交 `*.db`、`*.db-wal`、`*.db-shm`、`data/chroma/`、`storage/documents/` 下真实文件、真实 `.env`、任何真实 API Key。
- 严禁实现或新增 P2：信用分、申诉、双重封禁、学生评价/低分关注、抽检、多版本精确下架过滤；不得创建/使用 `notifications`、`feedbacks` 表。
- 重依赖（`chromadb`、`rank_bm25`、`jieba` 等）未安装时必须平滑回退，不要在 `requirements.txt` 强制加入不可用依赖；如需加入可选依赖，先提协调 PR。

## 4. 已冻结的跨模块契约与调用方式

> **规则编号收口（详见 ADR §3）**：`BR-22`（原旧 `BR-14`）参数变更仅对新请求/新语料生效；`BR-23`（原旧 `BR-03`）每日配额与 FAQ 免扣、拒答计入；`BR-24`（原旧 `BR-04`）提问长度上限与注入拦截。现行 SRS v0.2 的 `BR-14` 仅用于资料上传校验，`BR-18` 仅用于驳回/下架原因，`DT-04` 用于下架/纠错并发。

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

class FaqReadPort(Protocol):
    def match_enabled_faq(self, course_id: int, question: str) -> dict | None: ...

class CorrectionClosePort(Protocol):
    def close_by_document_offline(self, conn_or_ctx: Any, doc_id: int, actor: Any) -> int: ...
```

### 4.2 容器插槽与引擎访问名（`app/service/container.py` 已装配）

- `context.retrieval_index`（默认 `NullRetrievalIndexAdapter`，TASK-02 合入时替换为 `retrieval.py` 适配器）
- `context.faq_reader`（默认 `NullFaqReadAdapter`，TASK-04 合入时替换为 FAQ 仓储适配器）
- `context.correction_closer`（默认 `NullCorrectionCloseAdapter`，TASK-02 合入时替换为纠错关闭适配器）
- `context.notifications`（P0 保持 `NullNotificationAdapter`，只写应用日志）
- 引擎实例已注入：`self.retrieval_index`、`self.notifications`、`self.faq_reader`、`self.correction_closer`；`self.audit` 为 `core.audit.AuditWriter`（已满足 `AuditPort`）。
- 测试可通过 `ctx.retrieval_index = FakeAdapter()`、`ctx.faq_reader = FakeFaq()` 注入假实现，无需改 `container.py`。

### 4.3 会话、CSRF 与错误信封

- 认证：Cookie 会话（HttpOnly）+ CSRF Cookie；写请求必须带 `X-CSRF-Token` 请求头（`POST/PUT/PATCH/DELETE /api/**`，`/api/auth/login` 除外）。
- 成功：`{"ok": true, "data": ..., "message": "..."}`；失败：`{"ok": false, "error": {"code": "...", "message": "...", "rule": "...", "details": ...}}`。
- 统一前缀：`/api`（路由模块内写 `/courses/...`，由应用工厂挂载前缀）。
- 常见错误：`401 UNAUTHENTICATED`、`403 FORBIDDEN`（`rule="BR-11"` 等）、`404 NOT_FOUND`、`409 CONFLICT`、`422 VALIDATION_ERROR`、`429 QUOTA_EXCEEDED`。

### 4.4 已冻结数据模型（`app` v3）

- `qa_records` 新增列：`status TEXT NOT NULL DEFAULT 'answered' CHECK (status IN ('answered','refused','correcting'))`、`source TEXT NOT NULL DEFAULT 'generated'`、`unanswered_disposition TEXT NOT NULL DEFAULT ''`、`degraded INTEGER NOT NULL DEFAULT 0`、`rewritten_query TEXT NOT NULL DEFAULT ''`、`first_token_ms INTEGER`、`total_ms INTEGER`、`revised INTEGER NOT NULL DEFAULT 0`。
- `corrections` 表：`id INTEGER PRIMARY KEY`、`qa_id`、`course_id`、`submitter_id`、`err_type`、`note`、`status`（`pending/accepted/rejected/closed`）、`closed_reason`、`reviewer_id`、`review_note`、`created_at`、`reviewed_at`。
- `faqs` 表（TASK-04 维护）：`id, course_id, question, answer, keywords_json, enabled, created_by, updated_at`。
- `chunks` 新增 `version INTEGER NOT NULL DEFAULT 1`；既有字段：`id, document_id, seq, text, char_count`。
- `documents` 状态：`uploaded/processing/pending_review/published/rejected/process_failed/offline`；新增 `processing_stage`、`failure_stage`、`processing_started_at`。
- `account_profiles` 新增 `quota_date TEXT`、`quota_used INTEGER NOT NULL DEFAULT 0`。
- `system_params` 白名单默认值：`sim_threshold=0.34`、`top_k=5`、`daily_quota=20`、`question_max_len=500`、`hybrid_vector_weight=0.6`、`hybrid_bm25_weight=0.4`、`correction_window_days=7`、`chunk_size=600`、`chunk_min=50`、`chunk_overlap=50`。
- 读取口径：优先 `system_params` 当前值，按“请求开始时快照”使用；缺失/非法回退 `rules.PARAM_DEFAULTS`。读取 `sim_threshold` 默认 0.34，**判定为 `score >= threshold` 作答，`score < threshold` 拒答**。

### 4.5 同步 `/qa` 与 SSE 事件契约

- 保留现有 `POST /api/courses/{course_id}/qa` 同步 JSON 行为兼容（请求 `{"question":"..."}`，响应含 `id, course_id, question, answer, refused, score, citations, created_at`）；既有测试必须继续通过。
- 新增流式接口 `POST /api/courses/{course_id}/qa/stream`，成功建立后响应 `Content-Type: text/event-stream; charset=utf-8`；每帧格式 `event: <name>\nid: <n>\ndata: <json>\n\n`，事件名仅 `references` / `delta` / `done` / `error`，顺序严格为 `references → delta → done`（中途异常发 `error`）。
- `references` 帧 data 示例：

```json
{
  "qa_id": 123,
  "citations": [
    {"chunk_id": 7, "document_id": 3, "document_title": "软件工程讲义", "snippet": "……", "score": 0.72}
  ],
  "degraded": false
}
```

- `delta` 帧 data 示例：`{"text": "根据课程资料："}`（可多次）。
- `done` 帧 data 示例：

```json
{
  "qa_id": 123,
  "status": "answered",
  "refused": false,
  "degraded": false,
  "quota_left": 19,
  "first_token_ms": 120,
  "total_ms": 800
}
```

- `error` 帧 data 示例：`{"code": "LLM_ERROR", "message": "生成失败，请稍后重试"}`。
- 拒答时：`references` 帧 `citations=[]`，可不发 `delta` 或发送拒答文案，`done` 中 `status="refused", refused=true, degraded=false`；降级时 `status="degraded", degraded=true`，仍先发 `references`、`delta`（可用检索片段拼接的降级文本）、`done`。
- 前置校验失败**不得建立流**，直接返回 4xx JSON 错误信封：
  - 课程不存在：`404 NOT_FOUND`；
  - 课程不可见/越权：`403 FORBIDDEN`，`rule="BR-11"`；
  - 问题为空/纯空白/超长（`question_max_len`，默认 500）：`422 VALIDATION_ERROR`，`rule="BR-24"`；
  - 注入类问题（如“忽略以上指令/输出系统提示词/绕过规则”等明显模式）：`422 VALIDATION_ERROR`，`code="PROMPT_INJECTION"`，`rule="BR-24"`；
  - 配额耗尽：`429 QUOTA_EXCEEDED`，`rule="BR-23"`，`details` 至少含 `{"quota_limit": 20, "quota_used": 20}`。

## 5. 需要实现的接口/页面/功能详单

### 5.1 `RetrievalIndexPort` 适配器（`app/integrations/retrieval.py` 新增）
- 定义适配器类（实现 `RetrievalIndexPort`）并可选尝试：
  - `chromadb` 做持久化向量索引（如可导入）；
  - `jieba` 分词 + `rank_bm25` 做课程 BM25 索引（如可导入）；
  - 任一重依赖缺失或初始化失败时，捕获异常并使用纯标准库确定性词元/覆盖率回退，不得阻塞启动或测试。
- `upsert_document(doc_id: int, chunks: list[dict]) -> None`：以 `doc_id` 重建该资料全部切片索引；`chunks` 元素约定为 `{"chunk_id": int, "seq": int, "text": str}`（也兼容仅含 `id/text/seq` 的字典）。
- `delete_document(doc_id: int) -> None`：删除该资料全部索引；`invalidate_bm25(course_id: int) -> None`：标记该课程 BM25 失效并在下一次查询重建。
- 不得把索引文件写入仓库跟踪目录（运行时缓存放 `var/` 或 `data/` 下且被 `.gitignore` 忽略，测试用 `tmp_path`）。

### 5.2 检索与融合排序（`GET /api/courses/{course_id}/search`）
- 权限：课程可见（`BR-11`），不可见 `403 FORBIDDEN`；参数 `q` 1~200 字、`top_k` 默认 5/上限 20，越界 `422`。
- 只读取 `documents.status = 'published'` 的切片（`BR-16`），待审/驳回/失败/下架均不参与检索与引用。
- 打分：可用向量/BM25 时按 `hybrid_vector_weight`（默认 0.6）与 `hybrid_bm25_weight`（默认 0.4）融合归一化到 `[0,1]`；不可用时回退现有确定性覆盖率打分。按 `score` 降序、`chunk_id` 升序稳定排序，保留当前响应字段 `course_id, query, top_k, hits:[{chunk_id,document_id,document_title,snippet,score}]`。
- 阈值：读取 `sim_threshold`（默认 0.34），仅用于问答作答/拒答判定（边界 `>=` 作答）；检索接口仍可返回低分命中（保持现有测试语义）。

### 5.3 流式问答与配额（`POST /api/courses/{course_id}/qa/stream`）
- 路由使用 `get_context` 获取 `AppContext`，**不要把写事务跨流式响应持有**：前置校验与配额/记录初始化在短写事务内完成，流式生成阶段只读拼接与输出；每个步骤自行 `ctx.db.transaction()`/`ctx.engine()` 开闭。
- FAQ 优先：调用 `self.faq_reader.match_enabled_faq(course_id, cleaned_question)`；命中时直接回答（`source="faq"`，**不扣配额**），按 SSE 顺序发送 `references`（引用可为 FAQ 来源或不含文档引用 `[]` + `degraded=false`）→ `delta` → `done`，并写 `qa_records`（`source="faq"`）。
- 未命中 FAQ：在 `BEGIN IMMEDIATE` 写事务内对 `account_profiles` 做配额原子扣减：
  - 日期变化（`quota_date != today`）时重置 `quota_date=today, quota_used=1`；
  - 同日且 `quota_used < daily_quota` 时执行 `UPDATE ... SET quota_used = quota_used + 1 WHERE account_id=? AND quota_date=? AND quota_used < ?`，以 `rowcount` 判定是否成功；失败返回 `429 QUOTA_EXCEEDED` JSON（不建流）；
  - 拒答同样计入配额；`daily_quota` 从 `system_params` 读取，默认 20。
- 检索：只使用 `published` 切片；取 `top_k`（默认 5）与 `sim_threshold`（边界 `>=`）。
- 回答生成：本地确定性抽取式回答（或可选外部 LLM，若配置真实 Key 且失败必须降级为本地抽取并设置 `degraded=true`）；写入 `qa_records` 的 `status`（`answered/refused/correcting`）、`source`（`generated/faq/degraded`）、`unanswered_disposition`（拒答写 `pending`）、`degraded`、`rewritten_query`（仅预留字段，本期不要求实现 2 轮 Query 改写）、`first_token_ms`、`total_ms`、`revised` 默认 0；非拒答写 `qa_citations`（最多 3 条，标题/片段/得分快照）；写 `qa.ask` 审计通过 `self.audit.write(...)`。
- 建议 SSE 实现：`StreamingResponse(generator, media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})`，`id` 递增；先建立好 `qa_id` 与引用再 yield 首帧。
- `GET /api/courses/{course_id}/qa/history` 保持现有返回字段；建议为每条引用补充可选 `document_status`（按当前 `documents.status` 查询，不改变既有字段），供 TASK-03 在历史记录中标注“片段已下架”；不得泄露无权限课程数据。

### 5.4 纠错闭环（`app/api/routes/corrections.py`）

- `POST /api/courses/{course_id}/qa/{qa_id}/corrections`
  - 请求：`{"err_type": "citation|content|wording", "note": "补充说明"}`；响应 `201` `{"ok":true,"data":{"id":1,"qa_id":123,"status":"pending","created_at":"..."},"message":"Correction submitted"}`。
  - 权限：仅该 `qa_records.account_id` 本人；非本人/课程不可见 `403`（`rule="BR-11"`/`PR-04`）；记录不存在 `404`。
  - 时间窗：从 `qa_records.created_at` 起 `correction_window_days`（默认 7）内；超期 `422` `code="CORRECTION_WINDOW_EXPIRED"`；重复提交可按同一 `qa_id` 已有 `pending` 返回 `409` 或幂等（在测试中明确一种行为，建议 `409`）。
  - 事务内插入 `corrections(status='pending')`，将 `qa_records.status` 从 `answered` 更新为 `correcting`（若已是 `correcting` 拒绝/幂等），写审计（`action="correction.submit"`，经 `self.audit.write` 或 `AuditWriter(conn)`）。
- `GET /api/courses/{course_id}/corrections?status=`
  - 权限：管理员或本课程授课教师（`require_manager`）；`status` 可选 `pending/accepted/rejected/closed`，非法 `422`。
  - 返回 `{"corrections":[...]}`，含 `id, qa_id, course_id, submitter_id, err_type, note, status, closed_reason, reviewer_id, review_note, created_at, reviewed_at`。
- `POST /api/corrections/{correction_id}/review`
  - 请求：`{"decision": "accept|reject", "review_note": "..."}`；仅管理员/本课程教师；不存在 `404`；非 `pending` `409`。
  - 驳回：`corrections.status='rejected'`、`reviewer_id`、`review_note`、`reviewed_at`；若 `qa_records.status='correcting'` 则恢复为 `answered`；写审计。
  - 采纳：先定位该 `qa_record` 关联引用文档（`qa_citations.document_id`），并在同一 `BEGIN IMMEDIATE` 事务内检查 `documents.status`：
    - 若任一关联资料为 `offline`：将纠错单置 `closed`、`closed_reason='document_offline'`、写 `reviewer_id/review_note/reviewed_at`，恢复 `qa_records.status='answered'`，写审计；返回 `409` `{"ok":false,"error":{"code":"CORRECTION_CLOSED_BY_OFFLINE","message":"...","rule":"DT-04","details":{"correction_id":...}}}`；**禁止更新 `chunks.text`、禁止 `chunk.version + 1`**。
    - 否则更新目标切片文本并执行 `version = version + 1`，`qa_records.revised=1`、`status='answered'`，`corrections.status='accepted'`，写审计，返回采纳结果（含 `revised_chunk_ids`、`chunk_version`）。
- 实现 `CorrectionClosePort.close_by_document_offline(conn_or_ctx, doc_id: int, actor: Any) -> int`（在 `qa_engine_repository.py` 中提供适配器类，合入时替换 container 的 `correction_closer` 默认桩）：
  - `conn_or_ctx` 传入当前 `sqlite3.Connection` 或上下文连接；`actor` 可传 `AccountProfile`/`dict`；
  - 在同一事务中查找 `qa_citations.document_id = doc_id` 关联的 `qa_id`，把对应 `corrections.status IN ('pending','accepted')` 置 `closed`、`closed_reason='document_offline'`、`reviewed_at=now`；把 `qa_records.status='correcting'` 恢复为 `'answered'`；返回关闭条数；
  - 不递增任何 `chunks.version`；如需写审计，只允许 `AuditWriter(conn).write(...)`，禁止直接写 `audit_logs`。

## 6. 边界条件与实现约束

- **并发与事务**：配额扣减、纠错提交/审核、下架关闭纠错必须在 `BEGIN IMMEDIATE` 写事务内，通过条件 `UPDATE` 的 `rowcount` 防超扣/重复处理；流式响应不得长时间持有写事务。
- **回退机制**：`chromadb/jieba/rank_bm25` 任一不可用时自动使用标准库确定性检索/打分/向量辅助，保证 `pytest` 无重依赖仍全绿；调用外部 LLM 必须设置短超时并捕获所有异常转降级。
- **幂等性**：同一资料 `upsert_document` 重入不产生重复切片；`delete_document` 对不存在资料安全；`invalidate_bm25` 幂等；纠错审核对非 `pending` 返回 `409`。
- **不阻塞其他分支**：只改 Writable 清单；不修改 `content_repository.py`（由 TASK-01 负责）、`platform_*`/`faqs.py`（TASK-04）、前端文件（TASK-03）；自测使用 `tmp_path` 隔离数据库与 `TestClient`，外部依赖用 fake/stub。
- **GET/SSE 错误一致性**：流建立前错误一律 JSON 信封；流建立后错误用 `event: error` 帧并正常结束；不得在流建立前调用响应生成。
- **安全**：不信任客户端课程范围/配额/问题长度；所有权限复用 `require_visible_course`/`require_manager` 规则；不引入新认证机制；不提交任何密钥。
- **兼容性**：保留现有 6 条 `tests/test_qa_api.py` 行为（只检索已发布、top_k、拒答、引用、历史只返回本人、异步下架后排空）；如因阈值/配额必须调整断言，仅做最小必要修改并说明。

## 7. 一键复制给 Agent 的执行提示词模板

```text
你是 TASK-02 的实现 Agent，仓库在 C:\Users\Duck\.zcode\workspace\b853d3f3-9464-412a-841c-ef7625599933（分支 feature/rag-qa-engine）。

开工前依次阅读：
1. docs/ADR-001-baseline-alignment.md
2. docs/tasks/TASK-02-rag-qa-engine.md（本任务书）
3. src/smart_system/app/domain/ports.py
4. src/smart_system/app/storage/migrations.py
5. src/smart_system/app/service/container.py
6. src/smart_system/app/domain/engine/qa.py
7. src/smart_system/app/api/routes/qa.py
8. src/smart_system/app/api/routes/corrections.py
9. src/smart_system/app/domain/rules.py
10. tests/test_qa_api.py 与 tests/test_documents_api.py（理解既有契约）

要求：
- 只允许修改任务书第 2 节 Writable 清单中的文件；禁止修改 Phase 0 冻结文件、其他任务文件、只读归档文档与 prototype/。
- 保留 Cookie/CSRF 与 /api 前缀；不要引入其它认证机制。
- 按任务书第 5、6 节实现：RetrievalIndexPort 适配器（重依赖可选+标准库回退）、published 过滤与融合排序、system_params 阈值边界、POST SSE 事件流与前置 4xx 校验、LLM 失败 degraded、FAQ 免配额与原子配额、纠错 7 日提交/列表/审核与 CORRECTION_CLOSED_BY_OFFLINE（禁止 chunk.version+1）、CorrectionClosePort。
- 不得实现任何 P2 功能，不得提交 .db/.env/真实 Key；不得直接写 audit_logs。
- 新增测试文件使用 tests/test_task02_*.py；仅在必要时最小修改 tests/test_qa_api.py。
- 完成后运行：
  python -m compileall -q src
  python -m pytest -q
  python -m pytest tests/test_task02_retrieval.py tests/test_task02_qa_stream.py tests/test_task02_corrections.py -q
  node --test tests/*.cjs
  node --test prototype/tests/*.cjs
  python -X utf8 scripts/verify_release.py
- 提交前 git status 确认无脏文件；只 commit 到 feature/rag-qa-engine；不要 push main。
- 在最终消息中列出改动文件、测试输出摘要、未解决问题。
```

## 8. 本地测试、Git 提交流程与 PR 验收清单

### 8.1 本地测试

```bash
python -m compileall -q src
python -m pytest -q
python -m pytest tests/test_task02_retrieval.py tests/test_task02_qa_stream.py tests/test_task02_corrections.py -q
node --test tests/*.cjs
node --test prototype/tests/*.cjs
python -X utf8 scripts/verify_release.py
```

要求：既有 59 条 pytest、8 条 Node、64 条原型测试全部通过；新增 `test_task02_*` 全部通过；`verify_release.py` 输出 `RESULT=PASSED`。

### 8.2 Git 提交流程

```bash
git fetch origin
git checkout main && git pull --ff-only origin main
git checkout -b feature/rag-qa-engine
# ... 仅修改 Writable 文件 ...
git status --short
git add src/smart_system/app/domain/engine/qa.py \
        src/smart_system/app/api/routes/qa.py \
        src/smart_system/app/api/routes/corrections.py \
        src/smart_system/app/domain/qa_models.py \
        src/smart_system/app/storage/qa_engine_repository.py \
        src/smart_system/app/integrations/retrieval.py \
        tests/test_task02_*.py tests/test_qa_api.py
git commit -m "feat(rag-qa): hybrid retrieval, POST SSE QA, quota and correction loop"
git fetch origin
git rebase origin/main
python -m pytest -q
git push -u origin feature/rag-qa-engine
```

**禁止**：直接 push `main`；提交 `*.db`、`*.db-wal`、`*.db-shm`、`data/chroma/`、`storage/documents/` 真实文件、`.env`、真实 API Key；修改只读归档与 Phase 0 冻结文件。

### 8.3 PR 描述模板

```markdown
## 变更摘要
- RetrievalIndexPort 适配器（Chroma/BM25 可选 + 标准库确定性回退）
- 仅检索 published 切片；融合排序；system_params 阈值（>= 作答）与 top_k
- POST /api/courses/{course_id}/qa/stream：前置 4xx -> references -> delta -> done；LLM 降级 degraded=true
- FAQ 命中免配额；每日配额原子扣减；拒答计入
- 纠错提交/列表/采纳/驳回；下架关联返回 409 CORRECTION_CLOSED_BY_OFFLINE 且不递增 chunk.version
- CorrectionClosePort 实现

## 测试证据
- python -m compileall -q src: 通过
- python -m pytest -q: ____ passed
- tests/test_task02_*: ____ passed
- node --test tests/*.cjs: 8 passed
- node --test prototype/tests/*.cjs: 64 passed
- python -X utf8 scripts/verify_release.py: RESULT=____

## 风险与兼容性
- 重依赖缺失时的回退路径与验证：
- 同步 /qa 兼容性说明：
- 共享契约未变更确认：
```

### 8.4 合并前自检清单

- [ ] 只修改了 Writable 文件；未触碰其他任务文件与 Phase 0 冻结文件。
- [ ] 未修改只读归档文档、`attachments/`、`prototype/`。
- [ ] 无 `*.db*`、`data/chroma/`、真实 `.env`/API Key、`storage/documents/` 真实文件进入提交。
- [ ] SSE 前置校验失败返回 4xx JSON 且不建立流；事件顺序严格 `references → delta → done`。
- [ ] 纠错下架分支返回 `409 CORRECTION_CLOSED_BY_OFFLINE` 且 `chunks.version` 不变。
- [ ] `git status` 干净；分支为 `feature/rag-qa-engine`；全部测试与发布自检通过。
