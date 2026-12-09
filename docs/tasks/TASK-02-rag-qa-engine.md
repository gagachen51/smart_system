# TASK-02 RAG 检索与问答引擎（Chroma + BM25 + SSE + 配额 + 纠错）

| 项 | 内容 |
|---|---|
| 任务编号 | `TASK-02` |
| 功能分支 | `feature/rag-qa-engine` |
| 当前主责 | `沈家炜` |
| 仓库 | `https://github.com/gagachen51/smart_system.git` |
| 依据基线 | `系统概要设计说明书.md` v1.0；SRS v1.0 / V-13；`backend/app/models/`；`backend/app/schemas/dto.py` |
| 交付目标 | 一期 P0 的混合检索、SSE 问答、配额、引用、纠错闭环；为前端提供稳定事件流 |

---

## 1. 模块定位与专属分支信息

本任务负责系统“最核心的 RAG 链路”：

- Chroma 向量召回 + `jieba`/BM25 关键词召回 + 融合排序；
- 置信阈值拒答（`>= 0.55` 含边界，阈值可配置，需重校准）；
- 最近 2 轮 Query 改写；
- POST SSE 问答（`references → delta → done`）；
- 原子配额扣减、FAQ 优先（FAQ 查询归 TASK-04，本任务调用）；
- 引用快照、纠错提交/处理、纠错采纳版本 +1、下架保护。

**专属分支**：`feature/rag-qa-engine`（从 `main` 拉出，PR 合回 `main`）。

**关联 SRS 编号**：

| 类型 | 编号 |
|---|---|
| 功能需求 | FR-31、FR-32、FR-33、FR-34、FR-35、FR-41、FR-42（拒答登记） |
| 业务规则 | BR-02、BR-03、BR-05、BR-09、BR-10、BR-12 |
| 权限规则 | PR-02、PR-03、PR-04、PR-09、PR-10、PR-11 |
| 状态转换 | ST-14~ST-19、ST-21、ST-22 |
| 质量/验收 | NFR-01、NFR-03、NFR-09、NFR-11；AC-01~AC-03、AC-09、AC-16 |

---

## 2. 前置基线与公共红线（严禁触碰）

1. **严禁修改已定稿需求文档**：SRS、A/B 报告、`attachments/` 只读。
2. **严禁修改 `prototype/`**：原型仅作需求验证证据。
3. **严禁提交**：`*.db`、`data/chroma/`、`.env`、真实 `LLM_API_KEY`。
4. **不开发 P2**：评价/低分关注、信用分、申诉、封禁、抽检、多版本精确下架过滤不做。
5. **审计/通知统一接口**：只调用 `AuditService.write()` 与 `NotificationPort`；P0 通知为空适配器，不写 `notifications` 表。
6. **业务规则只在 Service 层实现**：路由只做鉴权/校验/序列化；前端不复制阈值、配额、引用规则。
7. **不改表结构**：11 张表字段由 `TASK-04` 统一维护；本任务只读写既有字段。
8. **跨模块契约**：检索只使用 `documents.status=published` 的 Chunk；下架/纠错必须遵守 DT-04。

---

## 3. 负责的文件目录与数据库表边界

### 3.1 需要新建/修改的代码

```text
backend/app/api/search.py
backend/app/api/qa.py
backend/app/api/corrections.py
backend/app/services/retrieval_service.py
backend/app/services/qa_service.py
backend/app/services/correction_service.py
backend/app/services/quota_service.py
backend/app/services/llm_service.py
backend/app/integrations/chroma.py
backend/app/integrations/bm25.py
backend/app/schemas/qa.py                 # 本模块新增 DTO，不改 dto.py 既有字段
backend/tests/test_retrieval.py
backend/tests/test_qa_sse.py
backend/tests/test_quota.py
backend/tests/test_corrections.py
```

> **共享协议只导入、不重定义**：`backend/app/services/ports.py` 已在 `main` 冻结；本任务实现 `RetrievalIndexPort` 的适配器时，必须 `from app.services.ports import RetrievalIndexPort, AuditPort, NotificationPort`，禁止新建同名 Protocol 或改签名。

**依赖的共享接口**：

- `TASK-01`：`documents`、`chunks` 已写入；`RetrievalIndexPort.upsert_document/delete_document` 由本任务实现。
- `TASK-04`：`AuditService.write()`、`NotificationPort`、`faqs` 查询、`system_params` 读取。

### 3.2 数据库表边界

| 表 | 权限 | 说明 |
|---|---|---|
| `qa_records` | 读写 | 问答记录、拒答登记、SSE 指标、软删除、收藏、纠错状态 |
| `qa_citations` | 读写 | 引用快照（资料名/章节/位置/片段/分数/下架标记） |
| `corrections` | 读写 | 纠错提交、采纳/驳回/关闭 |
| `chunks` | 读 + 版本更新 | 检索读取；纠错采纳 `version+1`、`text` 更新 |
| `documents` | 只读 | 校验 `published`；下架保护检查 `offline` |
| `users` | 配额原子更新 | `quota_date/quota_used` 行级原子更新 |
| `system_params` | 只读 | `sim_threshold/top_k/daily_quota/question_max_len/...` |
| `faqs` | 只读 | FAQ 优先命中（维护归 TASK-04） |
| `audit_logs` | 写（经 `AuditService`） | 纠错处理、参数影响等 |

---

## 4. 负责接口契约详单（API Specification）

统一前缀 `/api/v1`；除特定说明外均需 JWT。错误信封：

```json
{"error":{"code":"QUOTA_EXCEEDED","message":"已达每日提问配额 20 次，次日 0 点恢复","rule":"BR-03","request_id":"req-..."}}
```

### 4.1 混合检索

```http
GET /api/v1/courses/{course_id}/search?q=数据流图&doc_type=课件&chapter=第3章&top_k=5
Authorization: Bearer <JWT>
```

```json
{
  "query": "数据流图",
  "items": [
    {
      "chunk_id": "C01-S02",
      "doc_id": 1,
      "doc_title": "软件工程-第3章-需求分析",
      "doc_type": "课件",
      "chapter": "第 3 章",
      "loc": "切片 2/7",
      "snippet": "结构化分析方法使用数据流图（DFD）……",
      "score": 0.72
    }
  ],
  "total": 1,
  "fused": true
}
```

- 权限：学生（本课程/公开）、教师（所授课程）；`sysadmin` 可全局。
- 错误：`403 COURSE_SCOPE_DENIED`、`403 FORBIDDEN`、`422 VALIDATION_ERROR`。

### 4.2 切片原文

```http
GET /api/v1/chunks/{chunk_id}
Authorization: Bearer <JWT>
```

```json
{"id":"C01-S02","doc_id":1,"seq":2,"chapter":"第 3 章","loc":"切片 2/7","text":"……","version":1}
```

- 权限：同检索；已下架/未发布切片不可返回（或返回 `404`）。

### 4.3 SSE 问答

```http
POST /api/v1/courses/{course_id}/qa/stream
Authorization: Bearer <JWT>
Content-Type: application/json
Accept: text/event-stream

{"question":"什么是数据流图？","history":["上一轮问题","上上轮问题"]}
```

响应头：

```text
Content-Type: text/event-stream; charset=utf-8
Cache-Control: no-cache
X-Accel-Buffering: no
```

事件顺序：`references` → `delta`（多次）→ `done`；异常 `error`。

```text
event: references
data: {"qa_id":"Q-20261209-001","degraded":false,"citations":[{"no":1,"chunk_id":"C01-S02","doc_id":1,"doc_title":"软件工程-第3章-需求分析","chapter":"第 3 章","loc":"切片 2/7","snippet":"结构化分析方法使用数据流图（DFD）……","score":0.72}]}

event: delta
data: {"text":"需求分析阶段的核心产出是"}

event: delta
data: {"text":"需求规格说明书，并用数据流图描述加工与数据流动。"}

event: done
data: {"qa_id":"Q-20261209-001","status":"answered","quota_left":19,"ttft_ms":820,"total_ms":3400,"degraded":false,"refusal":false}
```

拒答：

```text
event: done
data: {"qa_id":"Q-20261209-002","status":"refused","refusal":true,"suggestion":"可尝试关键词：需求分析、数据流图、ER 图","quota_left":19,"ttft_ms":300,"total_ms":520}
```

降级（ST-17）：

```text
event: references
data: {"qa_id":"Q-20261209-003","degraded":true,"citations":[...]}

event: done
data: {"qa_id":"Q-20261209-003","status":"answered","degraded":true,"message":"生成服务暂不可用，已返回检索原文片段","quota_left":19}
```

- 权限：仅学生（PR-02）。
- 前置失败（未开始流）直接返回 4xx JSON：`403 COURSE_SCOPE_DENIED`、`422 QUESTION_TOO_LONG`、`422 INJECTION_BLOCKED`、`429 QUOTA_EXCEEDED`。
- 流中异常：`event: error`，`data: {"code":"LLM_TIMEOUT","message":"生成服务暂不可用","degraded":true}`。

### 4.4 问答详情 / 历史 / 删除 / 收藏

```http
GET /api/v1/qa/{qa_id}
GET /api/v1/qa?status=refused&source=generated&keyword=数据流图&page=1&page_size=20
DELETE /api/v1/qa/{qa_id}
POST /api/v1/qa/{qa_id}/favorite
```

```json
{"id":"Q-20261209-001","question":"什么是数据流图？","answer":"……","status":"answered","source":"generated","citations":[{"no":1,"chunk_id":"C01-S02","score":0.72}],"quota_left":19}
```

- 权限：学生仅本人；教师仅本课程业务记录；管理员按审计范围。
- 错误：`403 FORBIDDEN`、`404 NOT_FOUND`、`409 DOC_STATUS_CONFLICT`（不适用状态）。

### 4.5 引用卡片

```http
GET /api/v1/qa/{qa_id}/citations
```

```json
{"items":[{"no":1,"chunk_id":"C01-S02","doc_id":1,"doc_title":"软件工程-第3章-需求分析","chapter":"第 3 章","loc":"切片 2/7","snippet":"……","score":0.72,"offline":false}]}
```

### 4.6 纠错提交 / 列表 / 处理

```http
POST /api/v1/qa/{qa_id}/corrections
Content-Type: application/json

{"err_type":"citation","note":"答案未说明数据字典的定义作用"}
```

```json
{"correction_id":"COR-03","qa_id":"Q-20261209-001","status":"pending","window_days":7}
```

```http
GET /api/v1/corrections?status=pending
POST /api/v1/corrections/{correction_id}/review
Content-Type: application/json

{"decision":"accept","note":"已核对课件原文并修订","new_text":"修订后的切片文本……"}
```

```json
{"correction_id":"COR-03","status":"accepted","qa_id":"Q-20261209-001","revised_chunk_ids":["C01-S02"],"chunk_version":2}
```

- 权限：提交仅本人且答案生成 7 日内（PR-09）；处理仅本课程教师（PR-10）。
- 错误：`422 CORRECTION_WINDOW_EXPIRED`、`403 FORBIDDEN`、`409 CORRECTION_CLOSED_BY_OFFLINE`、`404 NOT_FOUND`。

### 4.7 错误码映射

| HTTP | code | 规则 |
|---|---|---|
| 403 | `COURSE_SCOPE_DENIED` | BR-11 |
| 422 | `QUESTION_TOO_LONG` | BR-04（>1000 字） |
| 422 | `INJECTION_BLOCKED` | BR-04/EX-04 |
| 429 | `QUOTA_EXCEEDED` | BR-03 |
| 422 | `CORRECTION_WINDOW_EXPIRED` | BR-10 |
| 409 | `CORRECTION_CLOSED_BY_OFFLINE` | BR-09/DT-04 |
| 200 SSE | `NO_EVIDENCE`（done.refusal=true） | BR-02 |
| 200 SSE | `GENERATION_DEGRADED`（done.degraded=true） | ST-17 |

---

## 5. 核心业务逻辑与实现约束（Sprint 1~3）

### 5.1 混合检索与阈值拒答

- Chroma collection `course_chunks`：向量 ID `chunk:<chunk_id>`；metadata `course_id/doc_id/chunk_id/status`。
- BM25：`rank_bm25.BM25Okapi` + `jieba` 分词；启动时从已发布 Chunk 重建；按课程缓存。
- 候选：Chroma top 20 + BM25 top 20，按 `chunk_id` 去重。
- 归一化：向量分与 BM25 分分别 min-max；`fusion = 0.6*vector_norm + 0.4*bm25_norm`（权重从 `system_params` 读取）。
- topK=5；`top_fusion >= sim_threshold`（默认 0.55，含边界）→ 有依据；否则拒答。
- 引用：仅取融合分达阈值的 1~3 条；写 `qa_citations` 快照。
- 发布/下架/纠错后调用 `invalidate_bm25(course_id)`；Chroma 对应 upsert/delete。

### 5.2 最近 2 轮 Query 改写

- 取同用户、同课程最近 2 条已完成问答（排除 FAQ/已删除），将原问题 + 最近 2 轮摘要交给 LLM 改写。
- 改写结果写 `qa_records.rewritten_query`；失败回退原问题，不阻塞问答。
- 不做无限多轮，不跨课程。

### 5.3 SSE 编排

1. 前置校验：JWT/学生角色/课程范围/长度 ≤1000/注入检测/配额。
2. FAQ 优先（调用 TASK-04 的 FAQ 查询）：命中直接 `done`，不扣配额。
3. 配额原子更新：`UPDATE users SET quota_used=quota_used+1 WHERE id=? AND quota_date=? AND quota_used < ?`；日期变化先重置。
4. 检索 → 写 `qa_records(status=retrieving)` → 发送 `references` → 生成 → `delta` → `done`。
5. 拒答：`status=refused`、`unanswered_disposition=pending`、配额照计；`done.refusal=true`。
6. 生成失败：降级 `source=degraded`，返回 topK 原文片段，`done.degraded=true`。
7. TTFT/总耗时写 `first_token_ms/total_ms`。

### 5.4 纠错闭环与下架保护

- 提交：本人 + 答案生成 7 日内；`qa_records.status: answered → correcting`；写 `corrections(pending)`。
- 采纳：
  1. `corrections`、`qa_records`、`chunks`、`documents` 行锁；
  2. 若关联 `documents.status=offline`：`corrections.status=closed`、`qa.status=answered`、审计、返回 `CORRECTION_CLOSED_BY_OFFLINE`，**禁止 version+1**；
  3. 否则更新 `chunk.text`、`chunk.version+1`、`qa.revised=true`、`corrections.status=accepted`；
  4. 提交后更新 Chroma、`invalidate_bm25(course_id)`。
- 驳回：理由必填；恢复 `answered`；通知。

### 5.5 Sprint 拆分

| Sprint | 本任务范围 | 验收 |
|---|---|---|
| Sprint 1（D1~D4） | 用种子 Chunk 做 Chroma+BM25 检索、topK/阈值、SSE 骨架、配额 | 检索返回引用；SSE 事件顺序正确；配额不超发 |
| Sprint 2（D5~D9） | 2 轮改写、拒答/降级、纠错提交/处理、下架保护、索引刷新 | 无依据拒答；采纳版本 +1；已下架拒绝 |
| Sprint 3（D10~D14） | 30~50 条问答集评测、阈值校准、TTFT 采样、回归 | 命中率/拒答率有报告；pytest 全绿 |

---

## 6. 一键复制给 AI Agent 的执行提示词（Prompt Template）

```text
你是小组 25 的 RAG 工程师，负责 TASK-02，分支 feature/rag-qa-engine。
仓库：https://github.com/gagachen51/smart_system.git
工作区：C:\Users\Duck\Desktop\专业

先阅读：
- 系统概要设计说明书.md 第 3.3~3.7、4.3、5.2~5.5 节
- docs/TEAM_WORKFLOW.md
- backend/app/models/、backend/app/schemas/dto.py
- backend/scripts/seed.py、web/js/sse.js

任务：实现 Chroma+BM25 混合检索、阈值拒答、2 轮 Query 改写、POST SSE、配额、引用、纠错闭环。

必须遵守：
1) 只检索已发布 Document 的 Chunk；Chroma metadata 过滤 course_id/doc_id/status；
2) 融合分 = 0.6*向量归一 + 0.4*BM25 归一；topK=5；阈值从 system_params.sim_threshold 读取（默认 0.55，含边界）；
3) SSE 顺序 references→delta→done，异常 error；前置校验失败返回 4xx JSON，不建流；
4) 配额原子更新 users.quota_date/quota_used；FAQ 命中不扣配额；拒答计入；
5) 纠错采纳前检查 documents.status != offline；下架后拒绝并 closed；发布/下架/纠错后 invalidate_bm25(course_id)；
6) 从 backend/app/services/ports.py 导入 RetrievalIndexPort/AuditPort/NotificationPort，禁止重定义同名协议；
7) 通知只调用 NotificationPort，审计只调用 AuditService；不写 notifications 表；
8) 不修改需求文档、attachments/、prototype/；不提交 .db/chroma/.env；不开发 P2。

交付：
- backend/app/api/search.py、qa.py、corrections.py
- backend/app/services/retrieval_service.py、qa_service.py、correction_service.py、quota_service.py、llm_service.py
- backend/app/integrations/chroma.py、bm25.py
- backend/app/schemas/qa.py
- backend/tests/test_retrieval.py、test_qa_sse.py、test_quota.py、test_corrections.py
- 路由与 Pydantic DTO 完成后，由 FastAPI 自动生成 /openapi.json 契约；禁止手工修改 docs/api/openapi.yaml

完成后运行 seed + pytest，报告修改文件、测试结果、未完成项与对 TASK-01/TASK-04 的依赖。
```

---

## 7. Git 分支开发、本地测试与 PR 规范

```bash
git clone https://github.com/gagachen51/smart_system.git
cd smart_system

git checkout main
git pull --ff-only origin main
git checkout feature/rag-qa-engine
git rebase main

python -m pip install -r backend/requirements.txt
python backend/scripts/seed.py

python -m compileall -q backend
pytest backend/tests -q

git status
git add backend/app backend/tests
git commit -m "feat(rag-qa): add hybrid retrieval, SSE QA, quota and correction loop"
git push origin feature/rag-qa-engine

# GitHub PR: base main <- feature/rag-qa-engine
# 关联 FR-31/32/33/34/35/41/42、BR-02/03/05/09/10/12、ST-14~ST-19、NFR-11
# 至少 1 名非作者 Review；CI 通过后 Squash merge
```

PR 检查：未改需求文档/附件/prototype；未提交 `.db`/`chroma`/`.env`；未开发 P2；SSE 事件顺序与错误码已核对；测试通过。
