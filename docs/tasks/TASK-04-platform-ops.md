# TASK-04 FAQ、未命中处置、运营看板 5 项指标、参数配置与交付脚本

## 1. 模块目标、专属分支与仓库信息

| 项 | 内容 |
|---|---|
| 任务编号 | `TASK-04` |
| 功能分支 | `feature/platform-ops`（从最新 `main` 重切） |
| 当前主责 | 刘建修 |
| 仓库 | `https://github.com/gagachen51/smart_system.git` |
| 开发基线 | `main`（`4e533fa` + Phase 0 冻结提交）；`docs/ADR-001-baseline-alignment.md` |
| 关联需求/规则 | `FR-04`、`FR-06`、`PR-04`、`PR-05`、`BR-22`、`BR-23`、`NFR-02`、`NFR-04` |
| 本期解决的体检问题 | `P0-6` 看板/参数/运维交付；`P2-1` seed 账号计数歧义；`P1-3` `FaqReadPort` 实现；`P0-1` 旧分支重切后的任务落地 |

**模块目标**：在冻结共享契约上完成平台支撑闭环：修复 `scripts/seed_demo.py` 幂等计数歧义；在 `faqs.py` 实现 FAQ 维护 CRUD 与 `FaqReadPort`（关键词全匹配优先）；在 `platform_ops.py` 实现未命中清单处置（复用 `qa_records`）、运营看板严格 5 项核心指标、管理员 `system_params` 白名单读写与 BR-22 生效口径；补齐只读 `scripts/evaluate.py`、`Dockerfile`、`docker-compose.yml`、`.dockerignore`；审计写入全部复用 `core/audit.py` 的 `AuditWriter`。

## 2. 独占可改文件清单（Writable）

| 路径 | 操作 | 说明 |
|---|---|---|
| `scripts/seed_demo.py` | 修改 | 统计实际新建账号数并输出 `DEMO_ACCOUNTS_CREATED`；保留兼容输出与幂等语义 |
| `src/smart_system/app/api/routes/faqs.py` | 修改（填充） | FAQ CRUD 路由；Phase 0 已挂载空 router |
| `src/smart_system/app/api/routes/platform_ops.py` | 修改（填充） | 未命中清单、dashboard、admin params 路由；Phase 0 已挂载空 router |
| `src/smart_system/app/domain/platform_ops.py` | 新增 | 参数白名单/校验、看板聚合纯规则、FAQ 匹配纯规则 |
| `src/smart_system/app/storage/platform_repository.py` | 新增 | FAQ、未命中、看板、参数仓储与 `FaqReadPort` 适配器（独立文件，不改 `content_repository.py`） |
| `scripts/evaluate.py` | 新增 | 只读评估脚本（不写数据库、不写审计） |
| `Dockerfile` | 新增 | 本地/演示容器镜像构建 |
| `docker-compose.yml` | 新增 | 一键启动应用与持久化卷 |
| `.dockerignore` | 新增 | 排除 `.git`、`var/`、`data/`、`.env`、缓存等 |
| `tests/test_task04_faqs.py` | 新增 | FAQ CRUD、权限、`FaqReadPort` 关键词全匹配优先 |
| `tests/test_task04_dashboard_params.py` | 新增 | 未命中处置、看板严格 5 项、参数白名单校验与 BR-22 |
| `tests/test_task04_seed_eval.py` | 新增 | seed 第二次 `DEMO_ACCOUNTS_CREATED=0`、evaluate 只读、Docker 文件存在 |
| `tests/test_seed_demo.py` | 修改（仅必要处） | 兼容既有断言；可增加第二次 `DEMO_ACCOUNTS_CREATED=0` 断言 |

> 新增测试文件名使用 `test_task04_*.py`；不要修改其他任务的测试文件。

## 3. 禁止触碰文件清单（Do-Not-Touch）

### 3.1 其他任务的独占文件
- TASK-01：`src/smart_system/app/domain/engine/documents.py`、`app/domain/content.py`、`app/storage/content_repository.py`、`app/api/routes/documents.py`、`app/service/startup.py`、`app/integrations/embedding.py`、`tests/test_task01_*`、`tests/test_documents_api.py`、`tests/test_auth_api.py`。
- TASK-02：`src/smart_system/app/domain/engine/qa.py`、`app/api/routes/qa.py`、`app/api/routes/corrections.py`、`app/domain/qa_models.py`、`app/storage/qa_engine_repository.py`、`app/integrations/retrieval.py`、`tests/test_task02_*`、`tests/test_qa_api.py`。
- TASK-03：`src/smart_system/core/web/core.js`、`src/smart_system/app/web/**`、`tests/frontend*.test.cjs`、`tests/support/**`、`tests/test_task03_*`。

### 3.2 Phase 0 已冻结共享文件
- `src/smart_system/app/domain/ports.py`
- `src/smart_system/app/storage/migrations.py`
- `src/smart_system/app/service/container.py`
- `src/smart_system/app/api/app.py`
- `src/smart_system/app/api/schemas_content.py`
- `src/smart_system/app/domain/rules.py`（可读取 `PARAM_*` / `PARAM_DEFAULTS`，不可改默认值/签名）
- `src/smart_system/core/http/app.py`、`src/smart_system/core/config.py`
- `.github/workflows/ci.yml`、`.env.example`
- `tests/test_migrations_audit.py`
- `docs/ADR-001-baseline-alignment.md`、`docs/tasks/TASK-*.md`

### 3.3 只读归档（任何分支均不得修改/移动/删除）
- `需求规格说明书.md`、`A-需求分析质量验证报告.md`、`B-AI智能体使用验证报告.md`
- `attachments/`、`prototype/`（含 `prototype/tests/`）

### 3.4 严禁提交与 P2 红线
- 严禁提交 `*.db`、`*.db-wal`、`*.db-shm`、`data/chroma/`、`storage/documents/` 下真实文件、真实 `.env`、任何真实 API Key。
- 严禁创建/使用 `notifications`、`feedbacks` 表或 `credit_score` 字段。
- **看板严禁加入 P2 指标**：学生评价、低分关注、切片引用排行、零结果词排行、申诉/信用分/抽检/多版本下架过滤等一律不实现、不返回。
- 审计只允许通过 `core/audit.py` 的 `AuditWriter`（引擎内 `self.audit.write(...)`）；禁止任何模块直接 `INSERT INTO audit_logs`。

## 4. 已冻结的跨模块契约与调用方式

> **规则编号收口（详见 ADR §3）**：管理员参数生效口径统一使用 `BR-22`（原旧 `BR-14`，现行 SRS v0.2 的 `BR-14` 专用于资料上传校验）；配额相关口径使用 `BR-23`（原旧 `BR-03`）。`BR-18` 仅用于驳回/下架原因，`DT-04` 用于下架/纠错并发。

### 4.1 端口签名（`src/smart_system/app/domain/ports.py`）

```python
class FaqReadPort(Protocol):
    def match_enabled_faq(self, course_id: int, question: str) -> dict | None: ...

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
```

- `context.faq_reader` 默认 `NullFaqReadAdapter`；TASK-04 在 `platform_repository.py` 提供实现 `FaqReadPort` 的适配器类，合入时替换 container 的 `faq_reader` 属性（或测试中 `ctx.faq_reader = Adapter(ctx)` 注入）。
- 引擎内可用属性：`self.faq_reader`、`self.audit`（`AuditWriter`）；其余 `retrieval_index`/`notifications`/`correction_closer` 由其他任务负责，TASK-04 不直接调用。
- 所有业务写操作通过 `ctx.engine(write=True)` 的同一事务完成；读取用 `ctx.engine(write=False)` 或只读事务；`AppError` 回滚，`Result` 仅在明确需要保留副作用时使用。

### 4.2 会话、CSRF 与错误信封

- 认证：Cookie 会话（HttpOnly）+ CSRF Cookie；写请求必须带 `X-CSRF-Token` 头（`POST/PUT/PATCH/DELETE /api/**`，`/api/auth/login` 除外）。
- 成功信封：`{"ok":true,"data":...,"message":"..."}`；失败信封：`{"ok":false,"error":{"code":"...","message":"...","rule":"...","details":...}}`。
- 路由统一前缀 `/api`（模块内写 `/courses/...`、`/admin/...`，应用工厂挂载前缀）。
- 常用错误：`401 UNAUTHENTICATED`、`403 FORBIDDEN`（`rule="PR-04"`/`PR-05`/`BR-11`）、`404 NOT_FOUND`、`409 CONFLICT`、`422 VALIDATION_ERROR`（`code="PARAM_INVALID"`/`ROSTER_INVALID`/`BR-18` 等）、`503 STORAGE_UNAVAILABLE`。

### 4.3 已冻结数据模型（`app` v3）

- `faqs`：`id INTEGER PRIMARY KEY`、`course_id`、`question`、`answer`、`keywords_json TEXT NOT NULL DEFAULT '[]'`、`enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1))`、`created_by TEXT`、`updated_at TEXT NOT NULL`。
- `qa_records` 新增列：`status TEXT NOT NULL DEFAULT 'answered' CHECK(status IN ('answered','refused','correcting'))`、`source TEXT NOT NULL DEFAULT 'generated'`、`unanswered_disposition TEXT NOT NULL DEFAULT ''`、`degraded INTEGER NOT NULL DEFAULT 0`、`rewritten_query TEXT NOT NULL DEFAULT ''`、`first_token_ms INTEGER`、`total_ms INTEGER`、`revised INTEGER NOT NULL DEFAULT 0`。
- `system_params`：`code TEXT PRIMARY KEY, value TEXT NOT NULL, updated_at TEXT NOT NULL, updated_by TEXT`；Phase 0 已初始化白名单默认值：
  `sim_threshold=0.34`、`top_k=5`、`daily_quota=20`、`question_max_len=500`、`hybrid_vector_weight=0.6`、`hybrid_bm25_weight=0.4`、`correction_window_days=7`、`chunk_size=600`、`chunk_min=50`、`chunk_overlap=50`。
- `documents` 既有字段：`id, course_id, title, doc_type, status, content, char_count, uploader_id, reason, retention_until, created_at, updated_at, published_at` 及 v3 `processing_stage, failure_stage, processing_started_at`。
- `account_profiles` 新增 `quota_date TEXT`、`quota_used INTEGER NOT NULL DEFAULT 0`。
- `corrections` 表由 TASK-02 写入/审核；TASK-04 不修改其结构，只通过 `qa_records`/`faqs`/`documents`/`system_params` 聚合。

### 4.4 参数白名单与类型（与 `rules.PARAM_DEFAULTS` 一致）

| code | 类型 | 建议范围 | 默认 |
|---|---|---|---|
| `sim_threshold` | float | `0.0 <= v <= 1.0` | `0.34`（保持现有测试） |
| `top_k` | int | `1 <= v <= 20` | `5` |
| `daily_quota` | int | `0 <= v <= 1000` | `20` |
| `question_max_len` | int | `1 <= v <= 2000` | `500` |
| `hybrid_vector_weight` | float | `0.0 <= v <= 1.0` | `0.6` |
| `hybrid_bm25_weight` | float | `0.0 <= v <= 1.0` | `0.4` |
| `correction_window_days` | int | `1 <= v <= 30` | `7` |
| `chunk_size` | int | `100 <= v <= 2000` | `600` |
| `chunk_min` | int | `0 <= v <= chunk_size` | `50` |
| `chunk_overlap` | int | `0 <= v <= chunk_size // 2` | `50` |

## 5. 需要实现的接口/页面/功能详单

### 5.1 `scripts/seed_demo.py` 幂等输出修复
- 在创建演示账号循环中统计 `created_accounts`（成功创建 +1；捕获 `Conflict` 不增加）。
- 输出保持兼容并消除歧义：

```text
DEMO_COURSES_READY=true
DEMO_ACCOUNTS_CREATED=<created_accounts>   # 新增：实际新建数；第二次运行应为 0
DEMO_ACCOUNTS_READY=3                      # 保留：配置的演示账号总数（兼容既有测试）
DEMO_DOCUMENTS_READY=<created_documents>
DEMO_CHUNKS_READY=<created_chunks>
DEMO_PASSWORD=Passw0rd!
```

- 不得改变课程/成员/资料/切片的首次与第二次幂等结果；不得引入 P2 字段。

### 5.2 FAQ 维护与 `FaqReadPort`（`app/api/routes/faqs.py` 与 `platform_repository.py`）

所有 FAQ 写接口需要管理员或本课程授课教师（`require_manager`，越权 `403`，规则 `PR-04`/`PR-05`）；课程不存在 `404`；FAQ 不属于该课程 `404`；非法字段 `422`。每次写操作在同事务内写审计（`faq.create`/`faq.update`/`faq.delete`，经 `self.audit.write(...)`）。

- `GET /api/courses/{course_id}/faqs`
  - 可访问课程的用户可读；管理员/本课程教师返回全部 FAQ，其他用户只返回 `enabled=1` 的 FAQ。
  - 响应：`{"ok":true,"data":{"faqs":[{"id":1,"course_id":1,"question":"作业提交格式是什么？","answer":"以课程平台要求格式提交……","keywords":["作业","格式"],"enabled":true,"created_by":"t1","updated_at":"2026-12-22 12:00:00"}]},"message":"OK"}`（`keywords` 由 `keywords_json` 解析为数组）。
- `POST /api/courses/{course_id}/faqs`
  - 请求：`{"question":"...","answer":"...","keywords":["作业","格式"],"enabled":true}`；`question`/`answer` 1~2000 字，`keywords` 0~20 项且每项 1~64 字；`enabled` 默认 `true`。
  - 成功 `201`，返回 FAQ 对象（含 `id`）；审计 `faq.create`。
- `PUT /api/courses/{course_id}/faqs/{faq_id}`
  - 请求任一字段：`question`、`answer`、`keywords`、`enabled`；成功 `200` 返回更新后的 FAQ 对象；审计 `faq.update`（before/after）。
- `DELETE /api/courses/{course_id}/faqs/{faq_id}`
  - 成功 `200` `{"deleted": true, "id": faq_id}`；审计 `faq.delete`。
- `FaqReadPort` 适配器（`platform_repository.py` 中类，例如 `FaqReadAdapter`）：
  - `match_enabled_faq(course_id: int, question: str) -> dict | None`
  - 只匹配 `enabled=1` 且属于该课程的 FAQ；关键词全匹配优先：将 `keywords_json` 解析为非空关键词列表，若所有关键词（忽略大小写）都出现在 `question` 中，视为命中；多条命中取关键词数最多/最新的一条；无关键词的 FAQ 仅在规范化问题完全一致时命中。
  - 返回 dict 至少含 `{"id", "course_id", "question", "answer", "keywords", "source": "faq"}`；未命中返回 `None`。匹配逻辑保持纯函数可单测。

### 5.3 未命中清单处置（`app/api/routes/platform_ops.py`）

- 数据复用 `qa_records`，不新建表；仅管理员或本课程授课教师可访问（`require_manager`）。
- `GET /api/courses/{course_id}/unanswered?status=pending&limit=20`
  - `status` 仅允许 `pending/supplemented/out_of_scope`（缺省 `pending`）；`limit` 1~100（默认 20）。
  - 查询该课程 `status='refused'` 且 `COALESCE(NULLIF(unanswered_disposition,''),'pending') = ?` 的记录。
  - 响应：`{"ok":true,"data":{"items":[{"id":12,"question":"敏捷宣言是哪一年发表的？","status":"refused","unanswered_disposition":"pending","created_at":"..."}],"total":1},"message":"OK"}`。
- `POST /api/courses/{course_id}/unanswered/{qa_id}/disposition`
  - 请求：`{"disposition":"pending|supplemented|out_of_scope","note":""}`；`note` 0~200 字。
  - 校验 `qa_id` 属于该课程且 `status='refused'`（或 `refused=1`），否则 `404`/`409`；更新 `qa_records.unanswered_disposition`（空/非法 `422`）；同事务写审计 `unanswered.disposition`（details 含 `note`）；返回 `{"qa_id": qa_id, "disposition": ...}`。

### 5.4 运营看板（`GET /api/courses/{course_id}/dashboard`）

- 权限：管理员或本课程授课教师（`require_manager`）；课程不存在 `404`，越权 `403`。
- **严格只返回 5 项核心指标**：总提问数、命中率、拒答率、未命中热点词、资料数量。**严禁**评价、低分关注、引用排行、零结果词排行等 P2 指标。
- 响应示例：

```json
{
  "ok": true,
  "data": {
    "course_id": 1,
    "kpis": {
      "total_questions": 128,
      "hit_rate": 0.82,
      "refusal_rate": 0.18,
      "document_count": 7
    },
    "unanswered_hotwords": [
      {"word": "敏捷宣言", "count": 6},
      {"word": "UML", "count": 4}
    ],
    "window": "last_7_days"
  },
  "message": "OK"
}
```

- 口径：
  - `total_questions`：该课程 `qa_records` 中非 FAQ 提问数（`source != 'faq'`），含拒答；
  - `hit_rate`：非 FAQ 提问中 `refused = 0`（或 `status='answered'`）占比，保留 4 位小数；分母为 0 时为 `0.0`；
  - `refusal_rate`：`refused = 1`（或 `status='refused'`）占比，保留 4 位小数；分母为 0 时为 `0.0`；
  - `document_count`：该课程 `documents` 总数（含各状态，排除已物理删除）；如实现口径调整需在测试中固定；
  - `unanswered_hotwords`：最近 7 天该课程 `refused=1` 的问题文本去除标点/停用词后，中文二元切分/英文单词统计 Top 5，返回 `[{"word": "...", "count": n}]`；无数据返回 `[]`。
- 聚合实现放在 `platform_repository.py`，只读查询，不写数据库、不写审计。

### 5.5 管理员参数接口（`BR-22`）

- `GET /api/admin/params`（仅系统管理员，`require_admin`，否则 `403` 规则 `PR-04`）
  - 从 `system_params` 读取白名单内 10 个 code，按固定顺序返回：
    `{"ok":true,"data":{"params":[{"code":"sim_threshold","value":"0.34","value_type":"float","updated_at":"...","updated_by":"system"}]},"message":"OK"}`。
  - 若表内缺少某个白名单 code，使用 `rules.PARAM_DEFAULTS` 补齐显示（不自动写表）。
- `PUT /api/admin/params/{code}`（仅管理员）
  - 请求体：`{"value": 0.55}`（JSON number 或 string 均可，统一转字符串存储）。
  - `code` 不在白名单 → `404 NOT_FOUND`；类型/范围不符合表 4.4 → `422 VALIDATION_ERROR` 且 `code="PARAM_INVALID"`、`rule="BR-22"`；`chunk_min > chunk_size` 或 `chunk_overlap > chunk_size // 2` 需拒绝 `422 PARAM_INVALID`。
  - 成功后 `UPDATE system_params SET value=?, updated_at=?, updated_by=? WHERE code=?`（不存在则 INSERT），写审计 `params.update`（before/after），返回更新后的参数对象。
  - **BR-22 生效口径**：仅更新参数表，不回溯修改已有 `qa_records`、`chunks`、`documents`；新请求/新语料在请求开始时读取新值。测试需验证更新后历史记录/切片保持不变。

### 5.6 运维交付脚本与容器

- `scripts/evaluate.py`：只读评估脚本。
  - CLI：`python -X utf8 scripts/evaluate.py [--db var/app.db] [--json]`；以 SQLite 只读方式（`file:...?mode=ro` 或先复制到临时文件）读取，统计课程/资料/切片/问答等基础计数并打印；**不得写数据库、不得写审计、不得修改现有数据**；数据库不存在时清晰报错并返回非 0；测试校验运行前后 DB 内容哈希一致。
- `Dockerfile`：
  - 基于 `python:3.12-slim`；安装 `requirements.txt`；非 root 用户运行（可选但推荐）；复制 `src/`、`scripts/`、`run.py`、`pyproject.toml`、`requirements.txt`、`project.json` 等运行所需文件；`EXPOSE 8010`；默认命令 `python run.py serve --host 0.0.0.0 --port 8010`；设置合理环境变量默认值（不写入真实密钥）。
- `docker-compose.yml`：
  - 单服务 `app` 构建当前目录；端口映射 `8010:8010`；卷挂载 `./var:/app/var`（以及按需 `./data:/app/data`）；环境变量示例（`SMART_SYSTEM_ENV=development`、`SMART_SYSTEM_DB_PATH=var/app.db`、`SMART_SYSTEM_HOST=0.0.0.0`、`SMART_SYSTEM_PORT=8010`、`SMART_SYSTEM_DEMO_MODE=false`，不得写真实 Key）；不引用外部服务。
- `.dockerignore`：排除 `.git`、`.github`、`var/`、`backup/`、`data/`、`.env`、`.env.*`、`__pycache__/`、`*.pyc`、`.pytest_cache/`、`.venv/`、`node_modules/`、`attachments/`、`prototype/`、测试缓存等。

## 6. 边界条件与实现约束

- **权限与安全**：所有管理接口复用 `require_manager`/`require_admin`/`require_visible_course`；不信任前端；不泄露其它课程数据；不返回密码/令牌字段；不写 `audit_logs` 以外审计入口。
- **事务与并发**：FAQ/未命中/参数写操作在 `BEGIN IMMEDIATE` 写事务内完成业务更新与审计；参数更新使用条件/原子 UPDATE；并发修改不产生半更新。
- **参数校验**：严格白名单；数字转换失败、范围越界、关系约束（`chunk_min/chunk_overlap/chunk_size`）均 `422 PARAM_INVALID`；未知参数 `404`；不得允许写入非白名单 code。
- **幂等性**：`seed_demo.py` 连续执行结果稳定（第二次 `DEMO_ACCOUNTS_CREATED=0`、资料/切片新增 0）；FAQ 重复创建允许（无唯一约束）但测试保持可预期；参数更新幂等。
- **只读评估**：`evaluate.py` 必须对只读打开失败有清晰错误；禁止在评估过程中执行迁移/写入；测试用 `tmp_path` 临时库验证内容哈希不变。
- **不阻塞其他分支**：只改 Writable 清单；不改 `content_repository.py`（TASK-01）、`qa.py`/`qa_engine_repository.py`（TASK-02）、前端（TASK-03）；新增仓储使用独立文件，测试通过 `ctx.faq_reader = Adapter(...)` 注入验证。
- **看板口径**：严格 5 项；字段名与响应结构固定；分母为 0 返回 0 而非除零异常；时间窗口/热点词空数据返回稳定结构。
- **兼容性**：既有 `tests/test_seed_demo.py` 对第一次运行 `DEMO_ACCOUNTS_READY=3`、资料/切片计数的断言必须继续通过；新增输出不得破坏解析。

## 7. 一键复制给 Agent 的执行提示词模板

```text
你是 TASK-04 的实现 Agent，仓库在 C:\Users\Duck\.zcode\workspace\b853d3f3-9464-412a-841c-ef7625599933（分支 feature/platform-ops）。

开工前依次阅读：
1. docs/ADR-001-baseline-alignment.md
2. docs/tasks/TASK-04-platform-ops.md（本任务书）
3. src/smart_system/app/domain/ports.py
4. src/smart_system/app/storage/migrations.py
5. src/smart_system/app/service/container.py
6. src/smart_system/app/api/routes/faqs.py 与 platform_ops.py
7. src/smart_system/app/domain/rules.py
8. scripts/seed_demo.py、tests/test_seed_demo.py

要求：
- 只允许修改任务书第 2 节 Writable 清单中的文件；禁止修改 Phase 0 冻结文件、其他任务文件、只读归档文档与 prototype/。
- 实现：seed 幂等计数（DEMO_ACCOUNTS_CREATED）；FAQ CRUD + FaqReadPort（关键词全匹配优先）；未命中清单处置（复用 qa_records）；dashboard 严格 5 项核心指标（禁止任何 P2 指标）；管理员 system_params 白名单读写与 BR-22 生效口径；scripts/evaluate.py 只读评估；Dockerfile、docker-compose.yml、.dockerignore。
- 审计只能经 core/audit.py 的 AuditWriter；不得创建/写 notifications/feedbacks；不得实现任何 P2 功能；不得提交 .db/.env/真实 Key。
- 新增测试使用 tests/test_task04_*.py；仅必要时最小修改 tests/test_seed_demo.py。
- 完成后运行：
  python -m compileall -q src
  python -m pytest -q
  python -m pytest tests/test_task04_faqs.py tests/test_task04_dashboard_params.py tests/test_task04_seed_eval.py -q
  node --test tests/*.cjs
  node --test prototype/tests/*.cjs
  python -X utf8 scripts/verify_release.py
- 提交前 git status 确认无脏文件；只 commit 到 feature/platform-ops；不要 push main。
- 在最终消息中列出改动文件、测试输出摘要、未解决问题。
```

## 8. 本地测试、Git 提交流程与 PR 验收清单

### 8.1 本地测试

```bash
python -m compileall -q src
python -m pytest -q
python -m pytest tests/test_task04_faqs.py tests/test_task04_dashboard_params.py tests/test_task04_seed_eval.py -q
node --test tests/*.cjs
node --test prototype/tests/*.cjs
python -X utf8 scripts/verify_release.py
```

要求：既有 59 条 pytest、8 条 Node、64 条原型测试全部通过；新增 `test_task04_*` 全部通过；`verify_release.py` 输出 `RESULT=PASSED`；`docker-compose config`（如本机有 Docker CLI）或 YAML 解析检查通过。

### 8.2 Git 提交流程

```bash
git fetch origin
git checkout main && git pull --ff-only origin main
git checkout -b feature/platform-ops
# ... 仅修改 Writable 文件 ...
git status --short
git add scripts/seed_demo.py \
        src/smart_system/app/api/routes/faqs.py \
        src/smart_system/app/api/routes/platform_ops.py \
        src/smart_system/app/domain/platform_ops.py \
        src/smart_system/app/storage/platform_repository.py \
        scripts/evaluate.py Dockerfile docker-compose.yml .dockerignore \
        tests/test_task04_*.py tests/test_seed_demo.py
git commit -m "feat(platform): add FAQ, unanswered, dashboard, params, evaluate and docker"
git fetch origin
git rebase origin/main
python -m pytest -q
git push -u origin feature/platform-ops
```

**禁止**：直接 push `main`；提交 `*.db`、`*.db-wal`、`*.db-shm`、`data/chroma/`、`storage/documents/` 真实文件、`.env`、真实 API Key；修改只读归档、Phase 0 冻结文件与看板 P2 指标。

### 8.3 PR 描述模板

```markdown
## 变更摘要
- seed_demo 输出 DEMO_ACCOUNTS_CREATED 实际新建数（第二次 0），保留兼容输出
- FAQ CRUD + FaqReadPort（关键词全匹配优先）
- 未命中清单处置复用 qa_records
- 看板严格 5 项核心指标（无 P2 指标）
- 管理员 system_params 白名单读写与 BR-22 生效口径
- evaluate.py 只读评估、Dockerfile/docker-compose/.dockerignore

## 测试证据
- python -m compileall -q src: 通过
- python -m pytest -q: ____ passed
- tests/test_task04_*: ____ passed
- node --test tests/*.cjs: 8 passed
- node --test prototype/tests/*.cjs: 64 passed
- python -X utf8 scripts/verify_release.py: RESULT=____

## 风险与兼容性
- 看板指标口径说明：
- 参数未回溯旧数据的测试证据：
- 共享契约未变更确认：
```

### 8.4 合并前自检清单

- [ ] 只修改了 Writable 文件；未触碰其他任务文件与 Phase 0 冻结文件。
- [ ] 未修改只读归档文档、`attachments/`、`prototype/`。
- [ ] 无 `*.db*`、`data/chroma/`、真实 `.env`/API Key、`storage/documents/` 真实文件进入提交。
- [ ] 看板仅返回 5 项指标，无 P2 指标；参数未知 code 404、非法值 422 `PARAM_INVALID`；修改参数不回溯历史数据。
- [ ] `faqs.py`/`platform_ops.py` 已填充路由且不修改 `app.py`/`container.py` 等冻结文件。
- [ ] `git status` 干净；分支为 `feature/platform-ops`；全部测试与发布自检通过。
