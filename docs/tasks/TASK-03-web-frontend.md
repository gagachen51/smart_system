# TASK-03 原生前端 SSE 解析、交互修复与错误态

## 1. 模块目标、专属分支与仓库信息

| 项 | 内容 |
|---|---|
| 任务编号 | `TASK-03` |
| 功能分支 | `feature/web-frontend`（从最新 `main` 重切） |
| 当前主责 | 陈高阳 |
| 仓库 | `https://github.com/gagachen51/smart_system.git` |
| 开发基线 | `main`（`4e533fa` + Phase 0 冻结提交）；`docs/ADR-001-baseline-alignment.md` |
| 关联需求/规则 | `FR-06`、`NFR-04`（原生经典脚本、无构建）、`BR-11`、`BR-18`、`BR-23`、`BR-24`、`ST-02`、`DT-04` |
| 本期解决的体检问题 | `P0-5` 前端 SSE/参考来源顺序；`P1-4` 前端错误信封覆盖；`P2-2` 导航监听重复绑定；`P2-4` 资料管理 UX；`P0-1` 旧分支重切后的任务落地 |

**模块目标**：在保留 `main` 现有经典脚本架构（`SEApp` 全局命名空间，无打包工具）和同源 Cookie/CSRF 会话的前提下，修复 `core.start()` 重复绑定导航监听、`documents.js` 原因输入框错位与校验缺失；为 `qa.js` 与新 `sse.js` 实现 `fetch() + ReadableStream` 解析 POST SSE，严格先渲染参考来源卡片再逐字追加正文，支持 `?mock=1` 演示与非流式回退，统一处理 `401/403/409/422/429` 错误信封、配额/耗时/降级/拒答展示与历史引用“片段已下架”标注。**严禁修改任何后端 Python 文件与 `prototype/`。**

## 2. 独占可改文件清单（Writable）

| 路径 | 操作 | 说明 |
|---|---|---|
| `src/smart_system/core/web/core.js` | 修改 | 修复 `core.start()` 重复绑定导航监听；保留 `core.api` CSRF/401 行为并补充错误信封辅助提示 |
| `src/smart_system/app/web/index.html` | 修改 | 引入新 `sse.js` 脚本标签（经典脚本顺序：core.js → views → sse.js/boot.js） |
| `src/smart_system/app/web/boot.js` | 修改 | `?mock=1` 演示开关；统一错误文案映射 |
| `src/smart_system/app/web/views/qa.js` | 修改 | SSE 事件消费、先参考来源后正文、拒答/降级/配额/耗时展示、非流式回退、历史引用下架标注 |
| `src/smart_system/app/web/views/documents.js` | 修改 | 修复 `process_failed` 重试旁多余原因输入框；驳回/下架前端非空校验与 `rule` 提示 |
| `src/smart_system/app/web/workspace.css` | 修改 | 流式状态/来源卡片/降级与拒答横幅/“片段已下架”徽标样式 |
| `src/smart_system/app/web/sse.js` | 新增 | 经典脚本挂载 `SEApp.sse`：POST SSE `fetch()+ReadableStream` 解析、mock 流、同步回退 |
| `tests/frontend.test.cjs` | 修改（仅必要处） | 现有 3 条前端断言适配（如新增资源/文案） |
| `tests/frontend_content.test.cjs` | 修改（仅必要处） | 现有 5 条断言适配 |
| `tests/support/frontend_harness.cjs` | 修改（仅必要处） | 允许加载新脚本/模拟流式响应；不得破坏既有 8 条测试 |
| `tests/support/task03_harness.cjs` | 新增 | 本任务专用 fake fetch/ReadableStream/DOM 辅助 |
| `tests/test_task03_sse.cjs` | 新增 | SSE 分帧、`references→delta→done`、错误帧、mock、非流式回退 |
| `tests/test_task03_views.cjs` | 新增 | 先来源后正文、导航监听只绑定一次、资料按钮/原因校验、错误文案映射 |

> 所有额外测试文件名使用 `test_task03_*.cjs`；不得修改其他任务的 Python 测试或后端文件。

## 3. 禁止触碰文件清单（Do-Not-Touch）

### 3.1 后端与其它任务文件（完全只读）
- 所有 `src/smart_system/**/*.py`（尤其 `app/domain/**`、`app/storage/**`、`app/api/**`、`app/service/**`、`core/**/*.py`）。
- TASK-01：`src/smart_system/app/domain/engine/documents.py`、`app/domain/content.py`、`app/storage/content_repository.py`、`app/api/routes/documents.py`、`app/service/startup.py`、`app/integrations/embedding.py`、`tests/test_task01_*`、`tests/test_documents_api.py`。
- TASK-02：`src/smart_system/app/domain/engine/qa.py`、`app/api/routes/qa.py`、`app/api/routes/corrections.py`、`app/domain/qa_models.py`、`app/storage/qa_engine_repository.py`、`app/integrations/retrieval.py`、`tests/test_task02_*`、`tests/test_qa_api.py`。
- TASK-04：`scripts/seed_demo.py`、`app/api/routes/faqs.py`、`app/api/routes/platform_ops.py`、`app/domain/platform_ops.py`、`app/storage/platform_repository.py`、`scripts/evaluate.py`、`Dockerfile`、`docker-compose.yml`、`.dockerignore`、`tests/test_task04_*`、`tests/test_seed_demo.py`。

### 3.2 Phase 0 已冻结共享文件
- `src/smart_system/app/domain/ports.py`
- `src/smart_system/app/storage/migrations.py`
- `src/smart_system/app/service/container.py`
- `src/smart_system/app/api/app.py`
- `src/smart_system/app/api/schemas_content.py`
- `src/smart_system/app/domain/rules.py`
- `src/smart_system/core/http/app.py`、`src/smart_system/core/config.py`
- `.github/workflows/ci.yml`、`.env.example`
- `tests/test_migrations_audit.py`
- `docs/ADR-001-baseline-alignment.md`、`docs/tasks/TASK-*.md`

### 3.3 只读归档（任何分支均不得修改/移动/删除）
- `需求规格说明书.md`、`A-需求分析质量验证报告.md`、`B-AI智能体使用验证报告.md`
- `attachments/`、`prototype/`（含 `prototype/tests/`）
- 不允许将 `prototype/` 样式或脚本复制进生产前端目录；生产前端只改 `src/smart_system/app/web/` 与 `src/smart_system/core/web/`。

### 3.4 严禁提交与 P2 红线
- 严禁提交 `*.db`、`*.db-wal`、`*.db-shm`、`data/chroma/`、`storage/documents/` 下真实文件、真实 `.env`、任何真实 API Key。
- 严禁实现或展示 P2：信用分、申诉、双重封禁、学生评价/低分关注、抽检、多版本精确下架过滤、切片引用排行/零结果词排行等。
- 严禁引入 Vue/Vite/Webpack/React 等构建框架；保持经典脚本与原生 DOM API。

## 4. 已冻结的跨模块契约与调用方式

> **规则编号收口（详见 ADR §3）**：前端错误提示中的 `rule="BR-23"`（原旧 `BR-03`）表示配额耗尽、`rule="BR-24"`（原旧 `BR-04`）表示提问长度/注入拦截；`BR-18` 仅表示驳回/下架原因必填，`DT-04` 表示下架/纠错并发。

### 4.1 页面与请求约定
- 页面由 FastAPI 同源提供：`GET /` 返回 `src/smart_system/app/web/index.html`；静态资源 `/static/core/*`、`/static/app/*`。
- 所有请求使用同源 Cookie（`credentials: 'same-origin'`）；写请求必须带 `X-CSRF-Token` 请求头（值取 `core.state.csrf` 或 Cookie `app_csrf`）；`POST /api/auth/login` 免 CSRF。
- 统一 `/api` 前缀；成功信封 `{"ok":true,"data":...,"message":"..."}`；失败信封 `{"ok":false,"error":{"code":"...","message":"...","rule":"...","details":...}}`。
- 现有路由（只消费、不修改后端）：
  - `POST /api/auth/login`、`POST /api/auth/logout`、`GET /api/auth/me`、`POST /api/auth/change-password`
  - `GET /api/courses`
  - `GET /api/courses/{course_id}/documents`、`POST /api/courses/{course_id}/documents`、`GET /api/documents/{document_id}`、`POST /api/documents/{document_id}/retry`、`POST /api/documents/{document_id}/review`、`POST /api/documents/{document_id}/offline`
  - `GET /api/courses/{course_id}/search`、`POST /api/courses/{course_id}/qa`、`GET /api/courses/{course_id}/qa/history`
  - 新增（由 TASK-02 提供，前端按契约接入）：`POST /api/courses/{course_id}/qa/stream`

### 4.2 冻结的 SSE 事件契约（与 TASK-02 一致）

`POST /api/courses/{course_id}/qa/stream` 请求体：`{"question":"..."}`；请求头：`Content-Type: application/json`、`Accept: text/event-stream`、`X-CSRF-Token: <token>`；Cookie 同源自动携带。成功响应 `Content-Type: text/event-stream; charset=utf-8`，帧格式 `event: <name>\nid: <n>\ndata: <json>\n\n`，事件严格顺序 `references → delta → done`（异常 `error`）：

```text
event: references
id: 1
data: {"qa_id":123,"citations":[{"chunk_id":7,"document_id":3,"document_title":"软件工程讲义","snippet":"……","score":0.72}],"degraded":false}

event: delta
id: 2
data: {"text":"根据课程资料："}

event: done
id: 3
data: {"qa_id":123,"status":"answered","refused":false,"degraded":false,"quota_left":19,"first_token_ms":120,"total_ms":800}
```

异常/降级：
- 帧内异常：`event: error`，data `{"code":"LLM_ERROR","message":"..."}`。
- 降级：`references.degraded=true` 或 `done.degraded=true`，`done.status="degraded"`，前端展示“生成服务降级，仅原文片段”。
- 拒答：`references.citations=[]`，`done.status="refused"`、`done.refused=true`。
- 前置校验失败（未建流）：`401 UNAUTHENTICATED`、`403 FORBIDDEN`（`rule="BR-11"`）、`422 VALIDATION_ERROR`（`code="PROMPT_INJECTION"` 或 `rule="BR-24"`）、`429 QUOTA_EXCEEDED`（`rule="BR-23"`），均为 JSON 错误信封；前端不得把它当作 SSE 流解析。

### 4.3 错误码/状态前端提示映射

| HTTP / code / rule | 前端提示与行为 |
|---|---|
| `401` / `UNAUTHENTICATED` | 清空登录态并回到登录面板（沿用 `core.onUnauthenticated`） |
| `403` / `FORBIDDEN` / `CSRF_FAILED` | 展示“无权限/会话校验失败，请刷新后重试” |
| `403` / `PASSWORD_CHANGE_REQUIRED` | 切到“设置新密码”面板 |
| `409` / `CORRECTION_CLOSED_BY_OFFLINE` | 展示“资料已下架，纠错单已关闭” |
| `409` / `CONFLICT` / `rule="ST-02"` | 展示状态冲突提示 |
| `422` / `PROMPT_INJECTION` | 展示“提问包含不允许的指令，已被拦截” |
| `422` / `rule="BR-18"` 或 `OFFLINE_REASON_REQUIRED` | 展示“驳回/下架必须填写原因”并聚焦原因输入框 |
| `422` / `VALIDATION_ERROR` | 按 `details` 字段或服务端 `message` 展示 |
| `429` / `QUOTA_EXCEEDED` | 展示“今日配额已用尽，次日恢复”并保留输入 |
| `429` / `RATE_LIMITED` | 展示服务端提示（登录重试限制） |

### 4.4 关键数据字段

- 引用（`citations` / `history.records[].citations[]`）：`chunk_id, document_id, document_title, snippet, score`；若后端补充 `document_status`，当其为 `'offline'`（或存在 `unavailable: true`）时卡片显示“片段已下架”徽标；缺失该字段不报错。
- 文档：`id, course_id, title, doc_type, status`（`uploaded/processing/pending_review/published/rejected/process_failed/offline`）、`char_count, reason, retention_until, created_at, updated_at, published_at`；`get/list` 返回 `can_manage`。
- 问答同步响应：`id, course_id, question, answer, refused, score, citations, created_at`。

## 5. 需要实现的接口/页面/功能详单

### 5.1 `core.js` 修复
- `core.start(options)` 只绑定一次 `#nav` 点击监听：增加模块级标记（如 `core._navBound`），重复调用 `core.start` 只更新导航按钮 DOM 与当前视图，不重复 `addEventListener`。
- `core.api` 保持现有 `X-CSRF-Token`、`credentials: 'same-origin'`、401 回调；错误对象继续携带 `code/status/rule/details/message`，供视图与提示映射使用。
- 可选新增 `core.errorText(error)` 统一把表 4.3 映射为中文提示，供 boot/views 复用。

### 5.2 `sse.js`（新增，经典脚本）
挂载到 `SEApp.sse`（例如 `core.sse` 或 `SEApp.sse`，需在 `index.html` 中先于 `boot.js` 加载）：

```js
SEApp.sse = {
  parseBlock(block) -> { event, id, data } | null,
  streamQa({ courseId, question, onEvent, fetchImpl }) -> Promise<void>,
  mockQaStream(onEvent) -> () => void
};
```

- `parseBlock`：解析 SSE 文本块，支持 `event:`/`id:`/`data:`、多行 `data:` 拼接、注释行 `:`、空行分隔、`\r\n` 归一化；`data` 优先 `JSON.parse`，失败回退 `{ text: raw }`。
- `streamQa`：使用 `fetch()`（默认全局 `fetch`，可注入 `fetchImpl`）向 `/api/courses/${courseId}/qa/stream` 发 POST；请求头含 `Content-Type: application/json`、`Accept: text/event-stream`、`X-CSRF-Token`；`credentials: 'same-origin'`。响应非 2xx 时解析 JSON 错误信封并抛出带 `code/status/rule/details` 的 Error（不得尝试流解析）。使用 `res.body.getReader()` + `TextDecoder('utf-8')` 增量解析，按 `\n\n` 分帧并回调 `onEvent({event,id,data})`；流结束时处理解码器 flush 与残留缓冲；无 `res.body` 时抛出明确错误。
- 非流式回退：当流接口返回 `404`/`405`（尚未合入）或 `res.body` 不可用且尚未收到任何事件时，回退调用 `POST /api/courses/${courseId}/qa`，将同步结果转换为事件序列：先 `references`（`qa_id: data.id`, `citations: data.citations`, `degraded: Boolean(data.degraded)`），再 `delta`（`data.answer` 整体或分片），最后 `done`（`status: data.refused ? 'refused' : (data.degraded ? 'degraded' : 'answered')`, `refused`, `degraded`, `quota_left: data.quota_left ?? null`, `first_token_ms: data.first_token_ms ?? null`, `total_ms: data.total_ms ?? null`）。
  - **注意**：`401/403/409/422/429` 等业务错误不得回退重试，直接抛给 UI。
- `mockQaStream(onEvent)`：不访问网络，按 `references → 多次 delta → done` 定时触发（可在约 1~2 秒内完成）；包含示例引用卡片与可中断清理函数（组件切换/重复提问时取消旧定时器）。当 URL 查询参数 `mock=1` 时由 `boot.js`/`qa.js` 启用。

### 5.3 `qa.js` 改造
- 渲染顺序：**参考来源卡片区在正文之前**；收到 `references` 事件立即渲染来源卡片（资料名、相关度/分数、片段），收到 `delta` 只向正文容器追加 `data.text`（打字机效果，使用 `textContent` 防 XSS），收到 `done` 更新状态/配额/耗时并恢复“提问”按钮。
- 提问过程中禁用按钮并展示“正在检索并生成…”；清理上一次正文/来源/定时器；页面切换或重复提交时中止旧流（`AbortController` 或 active token）。
- 展示拒答横幅（`refused`）、降级横幅（`degraded=true`：`生成服务降级，仅原文片段`）、剩余配额与耗时（`quota_left`、`first_token_ms`、`total_ms`）。
- `?mock=1` 模式：使用 `mockQaStream`，并展示本地演示课程/检索结果，不发起真实网络请求；普通模式保持调用真实 API。
- 历史接口（若视图展示历史）：对 `citation.document_status === 'offline'` 或 `citation.unavailable === true` 渲染“片段已下架”徽标；其余照常展示。
- 保留非流式回退（由 `sse.js` 处理时 UI 兼容同一 onEvent 接口）。

### 5.4 `documents.js` / `boot.js` / `workspace.css`
- `documents.js`：`managerControls(doc)` 中仅 `pending_review`（驳回）与 `published`（下架）渲染原因输入框；`process_failed` 的“重新处理”按钮不渲染原因输入框。点击驳回/下架前校验原因 `trim()` 非空，为空时本地 toast 提示“驳回/下架必须填写原因”并聚焦输入；服务端返回 `rule="BR-18"` 时展示同一提示。其余状态按钮保持现有 `data-doc-action` 等属性，便于现有测试与后续扩展。
- `boot.js`：增加错误码到中文提示的映射（至少覆盖表 4.3）；检测 `new URLSearchParams(location.search).get('mock') === '1'`：mock 模式跳过 `/api/auth/me` 登录门禁，直接展示工作区与演示课程数据；正常模式仍走登录/首登改密/退出流程；退出后再次登录不会重复绑定导航监听（依赖 core.js 修复）。
- `workspace.css`：为流式来源卡片、拒答/降级横幅、流式状态、历史“片段已下架”徽标补充样式；不引入外部字体/样式 CDN，满足现有 CSP `script-src 'self'; style-src 'self' 'unsafe-inline'`。
- HTML 转义：所有服务端数据继续经 `core.esc` 或 `textContent` 输出，禁止未转义 `innerHTML` 拼接。

## 6. 边界条件与实现约束

- **SSE 解析健壮性**：跨 chunk 分帧（帧被网络分片切开）、`\r\n`/`\n` 混用、多行 `data:`、空块/注释块、流无终止空行；`decoder.decode(value, { stream: true })` 与结束时 `decoder.decode()`；异常时调用 `reader.cancel()` 并恢复按钮。
- **状态隔离与幂等**：每个页面只保留一个活动流/计时器；重复点击被按钮 `disabled` 拦截；视图 `core.refresh()` 重新渲染后旧监听不重复叠加；`core.start` 导航监听只绑定一次。
- **回退边界**：仅对“流端点不可用（404/405）”或浏览器不支持流时回退同步 `/qa`；对 401/403/409/422/429 严禁回退；回退也要带 `X-CSRF-Token`。
- **无后端依赖的测试**：Node 测试使用 fake fetch/ReadableStream 与 `vm` harness，不启动浏览器/服务器；`node --test tests/*.cjs` 与 `node --test prototype/tests/*.cjs` 均需通过。
- **不阻塞其它分支**：只改 Writable 清单；不改任何 Python 后端文件；不修改 `prototype/` 与只读归档；不引入构建依赖/外部 CDN。
- **安全**：保持 CSP 兼容（内联脚本/外部域禁止）；不把 CSRF token 打印到日志；不信任客户端权限，越权仍由后端 403 返回。

## 7. 一键复制给 Agent 的执行提示词模板

```text
你是 TASK-03 的实现 Agent，仓库在 C:\Users\Duck\.zcode\workspace\b853d3f3-9464-412a-841c-ef7625599933（分支 feature/web-frontend）。

开工前依次阅读：
1. docs/ADR-001-baseline-alignment.md
2. docs/tasks/TASK-03-web-frontend.md（本任务书）
3. src/smart_system/app/web/index.html、boot.js、views/qa.js、views/documents.js、workspace.css
4. src/smart_system/core/web/core.js
5. tests/frontend.test.cjs、tests/frontend_content.test.cjs、tests/support/frontend_harness.cjs
6. docs/tasks/TASK-02-rag-qa-engine.md 中第 4.5 节 SSE 事件契约（只读参考）

要求：
- 只允许修改任务书第 2 节 Writable 清单中的前端文件与前端测试；禁止修改任何 Python 后端文件、Phase 0 冻结文件、其他任务文件、只读归档文档与 prototype/。
- 按任务书第 5、6 节实现：修复 core.start 重复监听；documents.js 原因输入框与 BR-18 前端校验；新增 sse.js（fetch + ReadableStream 解析 POST SSE、mock 流、非流式回退）；qa.js 先渲染参考来源卡片再追加正文，展示拒答/降级/配额/耗时与历史“片段已下架”；错误映射覆盖 401/403/409/422/429；?mock=1 演示开关。
- 保持经典脚本 SEApp 架构，不引入 Vue/Vite/Webpack/外部 CDN；所有输出转义防 XSS。
- 不得实现或展示任何 P2 功能，不得提交 .db/.env/真实 Key。
- 新增测试使用 tests/test_task03_*.cjs；仅必要时最小修改现有前端测试。
- 完成后运行：
  python -m compileall -q src
  python -m pytest -q
  node --test tests/*.cjs
  node --test prototype/tests/*.cjs
  python -X utf8 scripts/verify_release.py
- 提交前 git status 确认无脏文件；只 commit 到 feature/web-frontend；不要 push main。
- 在最终消息中列出改动文件、测试输出摘要、未解决问题。
```

## 8. 本地测试、Git 提交流程与 PR 验收清单

### 8.1 本地测试

```bash
python -m compileall -q src
python -m pytest -q
node --test tests/*.cjs
node --test prototype/tests/*.cjs
python -X utf8 scripts/verify_release.py
```

要求：既有 59 条 pytest、8 条 Node、64 条原型测试全部通过；新增 `tests/test_task03_*.cjs` 全部通过；`verify_release.py` 输出 `RESULT=PASSED`。

### 8.2 Git 提交流程

```bash
git fetch origin
git checkout main && git pull --ff-only origin main
git checkout -b feature/web-frontend
# ... 仅修改 Writable 文件 ...
git status --short
git add src/smart_system/core/web/core.js \
        src/smart_system/app/web/index.html \
        src/smart_system/app/web/boot.js \
        src/smart_system/app/web/views/qa.js \
        src/smart_system/app/web/views/documents.js \
        src/smart_system/app/web/workspace.css \
        src/smart_system/app/web/sse.js \
        tests/frontend.test.cjs tests/frontend_content.test.cjs \
        tests/support/frontend_harness.cjs tests/support/task03_harness.cjs \
        tests/test_task03_*.cjs
git commit -m "feat(web): add POST SSE parser, citation-first rendering and error handling"
git fetch origin
git rebase origin/main
node --test tests/*.cjs
git push -u origin feature/web-frontend
```

**禁止**：直接 push `main`；提交 `*.db`、`*.db-wal`、`*.db-shm`、`data/chroma/`、`storage/documents/` 真实文件、`.env`、真实 API Key；修改只读归档与 Phase 0 冻结文件；修改后端 Python 文件。

### 8.3 PR 描述模板

```markdown
## 变更摘要
- core.js 修复 core.start() 重复绑定导航点击监听
- 新增 app/web/sse.js：fetch + ReadableStream 解析 POST SSE、mock 流、同步 /qa 回退
- qa.js 先渲染参考来源卡片再追加 delta 正文；展示拒答/降级/配额/耗时；历史引用“片段已下架”
- documents.js 修复 process_failed 原因输入框；驳回/下架非空校验与 BR-18 提示
- 全局错误信封映射 401/403/409/422/429；?mock=1 演示开关

## 测试证据
- python -m compileall -q src: 通过
- python -m pytest -q: ____ passed
- node --test tests/*.cjs: ____ passed
- node --test prototype/tests/*.cjs: 64 passed
- python -X utf8 scripts/verify_release.py: RESULT=____

## 兼容性/联调说明
- 与 TASK-02 SSE 事件的联调情况：
- 未改后端与只读归档确认：
```

### 8.4 合并前自检清单

- [ ] 只修改了 Writable 前端文件与测试；未改后端 Python/Phase 0 冻结文件/其他任务文件。
- [ ] 未修改只读归档文档、`attachments/`、`prototype/`。
- [ ] 无 `*.db*`、`data/chroma/`、真实 `.env`/API Key、`storage/documents/` 真实文件进入提交。
- [ ] POST SSE 使用 `fetch()+ReadableStream`，先来源卡片后正文；401/403/409/422/429 错误提示正确。
- [ ] `?mock=1` 与真实后端模式均可切换；`core.start()` 重复调用不重复绑定监听。
- [ ] `git status` 干净；分支为 `feature/web-frontend`；全部测试与发布自检通过。
