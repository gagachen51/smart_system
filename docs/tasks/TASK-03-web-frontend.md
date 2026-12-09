# TASK-03 原生 ES Modules 生产前端（SSE 打字机 + 参考来源卡片）

| 项 | 内容 |
|---|---|
| 任务编号 | `TASK-03` |
| 功能分支 | `feature/web-frontend` |
| 当前主责 | `陈高阳` |
| 仓库 | `https://github.com/gagachen51/smart_system.git` |
| 依据基线 | `系统概要设计说明书.md` v1.0；`web/` 骨架；SRS v1.0 / V-13；`web/js/sse.js` |
| 交付目标 | 将 `web/` 骨架扩展为可联调的生产前端，覆盖 P0 主链路与 P1 核心页面 |

---

## 1. 模块定位与专属分支信息

本任务负责“学生/教师/管理员浏览器端”：

- 原生 ES Modules 单页应用，不引入 Vue/Vite/Webpack；
- 登录、课程、检索、SSE 问答、参考来源卡片、历史/收藏；
- 教师端资料管理、审核/驳回/下架、纠错处理、FAQ、未命中；
- 运营看板 5 项指标（总提问数、命中率、拒答率、未命中热点词、资料数量）；
- `?mock=1` 与真实后端切换，D1~D2 可零等待开发。

**专属分支**：`feature/web-frontend`（从 `main` 拉出，PR 合回 `main`）。

**关联 SRS 编号**：

| 类型 | 编号 |
|---|---|
| 功能需求 | FR-01、FR-31~FR-35、FR-41~FR-45、FR-61/62、FR-64~FR-69 |
| 业务规则 | BR-02、BR-03、BR-05、BR-09、BR-10、BR-12、BR-14 |
| 状态转换 | ST-10、ST-14~ST-19、ST-22（展示层） |
| 质量/验收 | NFR-05、NFR-10、NFR-11；AC-01~AC-16（页面走查） |

---

## 2. 前置基线与公共红线（严禁触碰）

1. **严禁修改已定稿需求文档**：SRS、A/B 报告、`attachments/` 只读。
2. **严禁修改 `prototype/`**：`prototype/` 是需求验证证据；生产前端只在 `web/`。
3. **严禁提交**：`*.db`、`data/chroma/`、`.env`、真实 API Key。
4. **不开发 P2**：不实现评价/低分关注、信用分、申诉、封禁、抽检、多版本精确下架。
5. **审计/通知不从前端直连**：前端只调用后端接口，不直连数据库/Chroma。
6. **不复制业务规则**：阈值、配额、纠错窗口、状态机由后端判定；前端只展示与提示。
7. **接口契约先行**：以 FastAPI 自动生成的 `/openapi.json`、`backend/app/schemas/dto.py` 与 `web/js/sse.js` 事件协议为准；字段变更必须与 TASK-01/02/04 同步，禁止手工维护 `openapi.yaml`。

---

## 3. 负责的文件目录与数据库表边界

### 3.1 需要新建/修改的代码

```text
web/index.html
web/css/style.css
web/js/api.js
web/js/sse.js
web/js/store.js
web/js/router.js                     # 可选：hash 路由/页面切换
web/js/views/login.js
web/js/views/library.js
web/js/views/qa.js
web/js/views/mine.js
web/js/views/admin-documents.js
web/js/views/quality.js
web/js/views/dashboard.js
web/js/components/toast.js
web/js/components/citation-card.js
web/js/components/error-banner.js
web/README.md
```

**前端不拥有数据库表**：只通过 `/api/v1` 读写；不直接访问 SQLite/Chroma。

### 3.2 对接接口（只读/调用）

| 页面 | 接口 |
|---|---|
| 登录 | `POST /auth/login`、`GET /me` |
| 课程/检索 | `GET /courses`、`GET /courses/{id}/search`、`GET /chunks/{id}` |
| 问答 | `POST /courses/{id}/qa/stream`、`GET /qa/{id}/citations` |
| 我的提问 | `GET /qa`、`DELETE /qa/{id}`、`POST /qa/{id}/favorite` |
| 资料管理 | `GET/POST /courses/{id}/documents`、`GET /documents/{id}`、`/chunks`、`POST /retry`、`/review`、`/offline` |
| 质量与反馈 | `GET /corrections`、`POST /corrections/{id}/review`、FAQ/未命中接口 |
| 看板 | `GET /courses/{id}/dashboard` |
| 管理 | `/admin/users`、`/admin/params`、`/admin/audit-logs`（按角色显示） |

---

## 4. 负责接口契约详单（前端对接核心）

统一 `API_BASE=/api/v1`；JWT 存 `sessionStorage`；所有请求带 `Authorization: Bearer <JWT>`。

### 4.1 登录

```http
POST /api/v1/auth/login
Content-Type: application/json

{"account":"S2023001","password":"Passw0rd!"}
```

```json
{"access_token":"eyJ...","token_type":"bearer","expires_in":86400,"user":{"id":4,"account":"S2023001","display_name":"张小明","role":"student"}}
```

- 前端：保存 token；401 统一清 token 并回登录。
- 错误：`401 AUTH_INVALID_CREDENTIALS`、`401 AUTH_TOKEN_EXPIRED`。

### 4.2 混合检索

```http
GET /api/v1/courses/{course_id}/search?q=数据流图&top_k=5
```

```json
{"items":[{"chunk_id":"C01-S02","doc_id":1,"doc_title":"软件工程-第3章-需求分析","doc_type":"课件","chapter":"第 3 章","loc":"切片 2/7","snippet":"……","score":0.72}],"total":1}
```

- 展示：资料名、章节、位置、片段、相似度；点击可打开切片原文。
- 错误：`403 COURSE_SCOPE_DENIED`。

### 4.3 SSE 问答

```http
POST /api/v1/courses/{course_id}/qa/stream
Content-Type: application/json
Accept: text/event-stream

{"question":"什么是数据流图？","history":[]}
```

事件：

```text
event: references
data: {"qa_id":"Q-...","degraded":false,"citations":[{"no":1,"chunk_id":"C01-S02","doc_title":"软件工程-第3章-需求分析","chapter":"第 3 章","loc":"切片 2/7","snippet":"……","score":0.72}]}

event: delta
data: {"text":"需求分析阶段的核心产出是"}

event: done
data: {"qa_id":"Q-...","status":"answered","quota_left":19,"ttft_ms":820,"total_ms":3400,"degraded":false,"refusal":false}
```

- **渲染顺序**：先收到 `references` 立即渲染参考来源卡片；`delta` 追加到正文，形成打字机效果；`done` 更新配额/耗时/状态。
- 拒答：`done.refusal=true`，正文显示 `suggestion`，不显示“编造答案”。
- 降级：`references.degraded=true` 或 `done.degraded=true`，显示“生成服务降级，仅原文片段”。
- 错误：前置 4xx JSON 用全局错误信封；流中 `error` 事件用横幅提示。

### 4.4 问答详情 / 引用

```http
GET /api/v1/qa/{qa_id}
GET /api/v1/qa/{qa_id}/citations
```

```json
{"items":[{"no":1,"chunk_id":"C01-S02","doc_title":"软件工程-第3章-需求分析","chapter":"第 3 章","loc":"切片 2/7","snippet":"……","score":0.72,"offline":false}]}
```

- 历史引用若 `offline=true`，卡片显示“片段已下架（BR-09）”。

### 4.5 资料管理

```http
POST /api/v1/courses/{course_id}/documents        # multipart
POST /api/v1/documents/{document_id}/retry
POST /api/v1/documents/{document_id}/review
POST /api/v1/documents/{document_id}/offline
```

```json
{"decision":"reject","reason":"第 3 节内容与教材口径不一致"}
```

```json
{"reason":"课件内容与最新教材不一致"}
```

- 下架必须二次确认并显示“整份资料下架、关联纠错单将关闭、禁止版本 +1”。
- 错误：`422 OFFLINE_REASON_REQUIRED`、`409 DOC_STATUS_CONFLICT`、`409 CORRECTION_CLOSED_BY_OFFLINE`。

### 4.6 看板

```http
GET /api/v1/courses/{course_id}/dashboard
```

```json
{"kpis":{"total_questions":128,"hit_rate":0.82,"refusal_rate":0.18,"document_count":7},"unanswered_hotwords":[{"word":"敏捷宣言","count":6}]}
```

- 仅渲染 5 项：总提问数、命中率、拒答率、未命中热点词、资料数量。
- 不渲染评价、低分关注、切片引用排行、零结果词排行（P2/后置）。

### 4.7 全局错误码提示

| HTTP/code | 前端提示 |
|---|---|
| 403 `COURSE_SCOPE_DENIED` | “你尚未选择该课程或无权限” |
| 429 `QUOTA_EXCEEDED` | “今日配额已用尽，次日 0 点恢复” |
| 422 `QUESTION_TOO_LONG` | “问题超过 1000 字，请精简后重试” |
| 422 `INJECTION_BLOCKED` | “提问包含不允许的指令，已被拦截” |
| 422 `OFFLINE_REASON_REQUIRED` | “下架必须填写原因” |
| 409 `CORRECTION_CLOSED_BY_OFFLINE` | “资料已下架，纠错单已关闭” |
| 401 `AUTH_TOKEN_EXPIRED` | 清 token，回登录页 |

---

## 5. 核心业务逻辑与实现约束（Sprint 1~3）

### 5.1 原生 ES Modules 拆分

- `api.js`：`request()` 统一封装 JWT、JSON、错误信封；`login/search/chunkDetail/...`。
- `sse.js`：`fetch()` + `ReadableStream` 解析 POST SSE（原生 `EventSource` 仅支持 GET）；`mockQaStream()` 用于 D1~D2。
- `store.js`：登录用户、当前课程、Mock 开关、页面状态。
- `views/*`：按页面拆分；`components/*`：引用卡片、Toast、错误横幅。
- 不引入框架/打包器；浏览器直接加载 ES Modules，需静态服务器（`python -m http.server 8080 --directory web`）。

### 5.2 SSE 渲染

- 先 `references`：立即渲染参考来源卡片（资料名/章节/位置/片段/相似度/“查看原文”）。
- `delta`：`answer.textContent += data.text`，保持滚动到底部；不要整块重绘。
- `done`：更新状态、配额、TTFT/总耗时；恢复“提问”按钮。
- `error`：显示错误横幅/Toast，保留已输出内容。
- 请求中禁止重复点击提问；支持“停止”按钮（AbortController，可选）。

### 5.3 Mock 与真实切换

- `?mock=1`：`mockQaStream()` 产生 `references`、多次 `delta`、`done`；检索/登录可用本地假数据。
- 去掉 `?mock=1`：调用真实 `/api/v1`；若 401，回登录。
- D1~D2 陈高阳先用 Mock 完成页面，D2 下午切真实接口；接口字段以 FastAPI `/openapi.json` 与 `backend/app/schemas/dto.py` 为准。

### 5.4 权限与页面可见性

- 学生：检索、问答、历史/收藏、纠错；不显示教师/管理员入口。
- 教师：资料管理、审核/驳回/下架、纠错处理、FAQ、未命中、看板。
- 管理员：用户/角色、参数、审计。
- 前端隐藏入口**不是权限控制**；越权由后端返回 403，前端展示错误。

### 5.5 Sprint 拆分

| Sprint | 本任务范围 | 验收 |
|---|---|---|
| Sprint 1（D1~D4） | 登录、课程、检索、SSE 问答、引用卡片；Mock→真实切换 | 学生完成“检索→提问→引用→历史”；SSE 打字机正常 |
| Sprint 2（D5~D9） | 资料管理、审核/下架、纠错处理、FAQ/未命中、看板 5 项 | 教师完成审核/下架/纠错；看板指标正确 |
| Sprint 3（D10~D14） | 错误码收口、移动端适配、走查截图、演示脚本 | 全页面走查通过；无控制台错误；演示可复现 |

---

## 6. 一键复制给 AI Agent 的执行提示词（Prompt Template）

```text
你是小组 25 的前端工程师，负责 TASK-03，分支 feature/web-frontend。
仓库：https://github.com/gagachen51/smart_system.git
工作区：C:\Users\Duck\Desktop\专业

先阅读：
- 系统概要设计说明书.md 第 2.5、3.6、5.2~5.6 节
- docs/TEAM_WORKFLOW.md
- web/README.md、web/js/api.js、web/js/sse.js、web/js/store.js、web/js/app.js
- prototype/index.html（只读参考，不修改 prototype/）

任务：把 web/ 骨架扩展为可联调的生产前端，覆盖登录、课程、检索、SSE 问答、参考来源卡片、历史/收藏、资料管理、纠错/FAQ/看板。

必须遵守：
1) 只用原生 ES Modules，不引入 Vue/Vite/Webpack；
2) POST SSE 用 fetch + ReadableStream，不用 EventSource；事件 references/delta/done/error；
3) 收到 references 先渲染参考来源卡片，delta 只追加正文；卡片展示资料名/章节/位置/片段/相似度；
4) 全局错误信封拦截：403 COURSE_SCOPE_DENIED、429 QUOTA_EXCEEDED、422 QUESTION_TOO_LONG、409 CORRECTION_CLOSED_BY_OFFLINE 等；
5) 不复制业务规则；不直连数据库/Chroma；不修改需求文档、attachments/、prototype/；不提交 .db/chroma/.env；不开发 P2；
6) D1~D2 用 ?mock=1 与 mockQaStream 演示，D2 下午切真实接口。

交付：
- web/index.html、web/css/style.css
- web/js/api.js、sse.js、store.js、app.js、router.js
- web/js/views/*.js、web/js/components/*.js
- 更新 web/README.md
- 可选：web/tests/smoke.md（手工走查步骤）

完成后：
- 对每个 js 文件运行 node --input-type=module --check
- 用静态服务器打开 ?mock=1 走查 SSE 与引用卡片
- 报告修改文件、走查结果、未完成项。
```

---

## 7. Git 分支开发、本地测试与 PR 规范

```bash
git clone https://github.com/gagachen51/smart_system.git
cd smart_system

git checkout main
git pull --ff-only origin main
git checkout feature/web-frontend
git rebase main

# 前端无需 Python 依赖即可 Mock 开发；联调时启动后端
python -m http.server 8080 --directory web
# 打开 http://127.0.0.1:8080/?mock=1

# 语法自测
for f in web/js/*.js web/js/views/*.js web/js/components/*.js; do
  node --input-type=module --check < "$f"
done

git status
git add web/
git commit -m "feat(web): implement ES modules UI, SSE typewriter and citation cards"
git push origin feature/web-frontend

# GitHub PR: base main <- feature/web-frontend
# 关联 FR-31~FR-35、FR-41~FR-45、FR-61/62、FR-64~FR-69、NFR-11
# 至少 1 名非作者 Review；CI 通过后 Squash merge
```

PR 检查：未改需求文档/附件/prototype；未提交 `.db`/`chroma`/`.env`；未开发 P2；SSE 事件顺序与错误提示已核对；Mock 与真实模式均可运行。
