# TASK-04 平台底座与运营支撑（FAQ / 未命中 / 看板 / 参数 / 审计 / 评测 / Docker）

| 项 | 内容 |
|---|---|
| 任务编号 | `TASK-04` |
| 功能分支 | `feature/platform-ops` |
| 当前主责 | `刘建修` |
| 仓库 | `https://github.com/gagachen51/smart_system.git` |
| 依据基线 | `系统概要设计说明书.md` v1.0；SRS v1.0 / V-13；`backend/app/models/`；`backend/app/schemas/dto.py` |
| 交付目标 | 数据底座、FAQ/未命中/看板/参数/审计接口、种子/CI/评测/Docker |

---

## 1. 模块定位与专属分支信息

本任务负责“横向支撑与运营”：

- 数据底座：11 张核心表的迁移/种子/测试数据；`Base.metadata.create_all()` + `seed.py`；
- 全局 `AuditService.write()` 切面；`NotificationPort` P0 空适配器；
- FAQ 关键词匹配优先（命中不扣配额）；
- 未命中清单处置（复用 `qa_records.status=refused`）；
- 运营看板 5 项指标（总提问数、命中率、拒答率、未命中热点词、资料数量）；
- 参数配置（BR-14 仅对新提问/新语料生效）；
- Sprint 3 标准问答集量化评估脚本、Dockerfile/docker-compose；
- 为 TASK-01/02/03 提供共享 Repository/DTO/CI 契约。

**专属分支**：`feature/platform-ops`（从 `main` 拉出，PR 合回 `main`）。

**关联 SRS 编号**：

| 类型 | 编号 |
|---|---|
| 功能需求 | FR-42、FR-43、FR-61、FR-62（可选后置）、FR-69、FR-71、FR-72；FR-36/FR-66（可选后置） |
| 业务规则 | BR-03（FAQ 免配额）、BR-08、BR-14、BR-16（可选） |
| 权限规则 | PR-12、PR-13、PR-15、PR-17/PR-18（不实现 P2） |
| 状态转换 | ST-13（仅记录/状态保持）、ST-16（拒答登记） |
| 质量/验收 | NFR-08、NFR-09、NFR-10；AC-12、AC-13、AC-15 |

---

## 2. 前置基线与公共红线（严禁触碰）

1. **严禁修改已定稿需求文档**：SRS、A/B 报告、`attachments/` 只读。
2. **严禁修改 `prototype/`**：原型是需求验证证据。
3. **严禁提交**：`*.db`、`*.db-wal`、`*.db-shm`、`data/chroma/`、`storage/documents/` 真实文件、`.env`、真实 API Key。
4. **不开发 P2**：信用分、申诉、双重封禁、评价/低分关注、抽检、多版本精确下架过滤不实现；看板不得出现评价/低分关注/引用排行。
5. **审计/通知统一接口**：所有模块只能调用 `AuditService.write()` 与 `NotificationPort`；P0 通知为空适配器，不写 `notifications` 表。
6. **11 张核心表不随意扩张**：`notifications`/`feedbacks` 为 P1 可选后置；不得为 P2 建表。
7. **业务规则只在 Service 层**：路由只做鉴权/校验/序列化；FAQ/看板/参数逻辑不得散落到前端。

---

## 3. 负责的文件目录与数据库表边界

### 3.1 需要新建/修改的代码

```text
backend/app/api/faqs.py
backend/app/api/dashboard.py
backend/app/api/admin.py              # params + audit-logs
backend/app/services/audit_service.py
backend/app/services/notification_port.py
backend/app/services/faq_service.py
backend/app/services/unanswered_service.py
backend/app/services/dashboard_service.py
backend/app/services/param_service.py
backend/app/repositories/faqs.py
backend/app/repositories/dashboard.py
backend/app/repositories/params.py
backend/app/repositories/audit_logs.py
backend/scripts/evaluate.py           # Sprint 3 标准问答集评估
backend/tests/test_faq.py
backend/tests/test_dashboard.py
backend/tests/test_params_audit.py
backend/tests/test_seed_smoke.py
Dockerfile
docker-compose.yml
.dockerignore
```

> **共享协议只导入、不重定义**：`backend/app/services/ports.py` 已在 `main` 冻结；`AuditService` 实现 `AuditPort`，`NotificationPort` 实现由本任务提供，必须 `from app.services.ports import AuditPort, NotificationPort`，禁止新建同名 Protocol 或改签名。

**共享契约**：`backend/app/schemas/dto.py`、`backend/app/models/`、`backend/scripts/seed.py` 由本任务维护；改动需通知 TASK-01/02/03。

### 3.2 数据库表边界

| 表 | 权限 | 说明 |
|---|---|---|
| `faqs` | 读写 | FAQ 维护、关键词匹配 |
| `qa_records` | 读 + 窄写 | 未命中清单（`status=refused` + `unanswered_disposition`）；看板聚合 |
| `documents` | 只读 | 看板资料数量、待审核数（只读） |
| `users` | 只读 | 看板不做个人明细；参数修改人 |
| `system_params` | 读写 | 参数配置、BR-14 生效口径 |
| `audit_logs` | 读写 | `AuditService.write()`；审计查询 |
| `notifications` | 不建表 | P1 可选后置；P0 空适配器 |
| `feedbacks` | 不建表 | P1 可选后置 |

---

## 4. 负责接口契约详单（API Specification）

统一前缀 `/api/v1`；除健康检查外均需 JWT。错误信封同设计说明书。

### 4.1 FAQ 列表 / 维护

```http
GET /api/v1/courses/{course_id}/faqs
POST /api/v1/courses/{course_id}/faqs
PUT /api/v1/courses/{course_id}/faqs/{faq_id}
DELETE /api/v1/courses/{course_id}/faqs/{faq_id}
```

新增：

```json
{"question":"作业提交格式是什么？","answer":"以 PDF 提交至课程平台……","keywords":["作业","格式"],"enabled":true}
```

```json
{"id":1,"course_id":1,"question":"作业提交格式是什么？","answer":"……","keywords":["作业","格式"],"enabled":true}
```

- 权限：GET 学生/教师；写仅本课程教师。
- FAQ 匹配：关键词全匹配优先（`M-09` 候选），命中直接返回 `source=faq`，**不扣配额**（BR-03）。
- 错误：`403 FORBIDDEN`、`404 NOT_FOUND`、`422 VALIDATION_ERROR`。

### 4.2 未命中清单

```http
GET /api/v1/courses/{course_id}/unanswered?status=pending
POST /api/v1/unanswered/{qa_id}/disposition
Content-Type: application/json

{"disposition":"supplemented","note":"已补充第 1 章资料"}
```

```json
{"qa_id":"Q-20261209-002","question":"敏捷宣言是哪一年发表的？","status":"refused","disposition":"supplemented"}
```

- 权限：仅本课程教师（PR-12）。
- 数据：复用 `qa_records`，不新建表；`disposition` 取值 `pending/supplemented/out_of_scope`。
- 错误：`403 FORBIDDEN`、`404 NOT_FOUND`、`422 VALIDATION_ERROR`。

### 4.3 运营看板（5 项）

```http
GET /api/v1/courses/{course_id}/dashboard
```

```json
{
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
}
```

- 权限：本课程教师/管理员（PR-12）。
- **只看 5 项**：总提问数、命中率、拒答率、未命中热点词、资料数量；**不实现**评价/低分关注/切片引用排行/零结果词排行。
- 命中率分母：全部提问（含拒答、不含 FAQ）；拒答率 = 拒答/全部提问。

### 4.4 参数配置

```http
GET /api/v1/admin/params
PUT /api/v1/admin/params/{code}
Content-Type: application/json

{"value":0.60}
```

```json
{"code":"sim_threshold","value_json":0.60,"value_type":"float","status":"candidate","updated_by":1}
```

- 权限：仅系统管理员（PR-13）。
- BR-14：参数变更仅对**变更后新提交的提问/新入库语料**生效；已有问答与已发布切片不变。
- 错误：`403 FORBIDDEN`、`422 PARAM_INVALID`、`404 NOT_FOUND`。

### 4.5 审计日志

```http
GET /api/v1/admin/audit-logs?actor_id=1&action=offline_document&from=2026-12-01&to=2026-12-09
```

```json
{"items":[{"id":42,"actor_id":2,"actor_role":"teacher","action":"offline_document","target_type":"document","target_id":"1","before_json":{"status":"published"},"after_json":{"status":"offline"},"ip":"127.0.0.1","created_at":"2026-12-09T10:00:00+08:00"}]}
```

- 权限：仅系统管理员（PR-15）。
- `AuditService.write()` 是唯一入口；业务模块不得直接写 `audit_logs`。

### 4.6 健康检查

```http
GET /api/v1/health
```

```json
{"status":"ok","service":"course-qa"}
```

---

## 5. 核心业务逻辑与实现约束（Sprint 1~3）

### 5.1 `AuditService.write()` 全局切面

`AuditService` 必须实现 `backend/app/services/ports.py` 已冻结的 `AuditPort`，签名不得变更：

```python
AuditService.write(
    db,
    actor_id: int | None,
    actor_role: str,
    action: str,
    target_type: str,
    target_id: str,
    before: dict | None,
    after: dict | None,
    ip: str = "",
)
```

- 所有上传/审核/驳回/下架/纠错/参数/FAQ/未命中处置均调用；业务事务内写入。
- 审计失败不应吞掉业务异常；返回 500 并回滚（或按团队约定记录后回滚）。
- 查询支持 `actor_id/action/target_type/from/to/page`。

### 5.2 `NotificationPort` P0 空适配器

协议已冻结在 `backend/app/services/ports.py`，禁止在本任务或数据库层重新定义：

```python
from app.services.ports import NotificationPort, NullNotificationAdapter

# P0 默认：直接使用 main 已提供的 NullNotificationAdapter（只写日志，不写表）
notification: NotificationPort = NullNotificationAdapter()

# P1 可选：新增表后再实现 DatabaseNotificationAdapter(NotificationPort)
```

- P0 使用 `NullNotificationAdapter`：只写应用日志/事件日志，**不写 `notifications` 表**。
- P1 可选时再实现 `DatabaseNotificationAdapter`（新增表，不在一期核心 11 张内）。

### 5.3 FAQ 关键词匹配优先

- 课程内 `enabled=true` 的 FAQ，按 `keywords` 全匹配优先；命中返回标准答案并标 `source=faq`。
- FAQ 命中在配额校验前判断，不扣配额；未命中再进入检索。
- 匹配策略为 M-09 候选；后续可加语义匹配，但一期保持关键词优先。

### 5.4 未命中清单

- 拒答时由 TASK-02 写 `qa_records(status=refused, unanswered_disposition='pending')`。
- 教师可标记 `supplemented`（补充资料）或 `out_of_scope`（超纲），写审计。
- 不新建 `unanswered_questions` 表；复用 `qa_records`。

### 5.5 看板 5 项指标

- 总提问数：`qa_records` 非 FAQ、非删除；
- 命中率：`answered / total`；
- 拒答率：`refused / total`；
- 未命中热点词：对 `refused` 问题做 `jieba` 分词，排除停用词，取 top N；
- 资料数量：本课程 `documents` 数量（可按状态细分，但只展示总数）。
- 不实现评价/低分关注/引用排行/零结果词排行（P2/后置）。

### 5.6 参数与 BR-14

- `GET/PUT /admin/params`；参数白名单：`sim_threshold/top_k/daily_quota/question_max_len/chunk_size/chunk_min/chunk_overlap/hybrid_vector_weight/hybrid_bm25_weight/correction_window_days/review_remind_hours`。
- 修改只更新 `system_params`，不回溯修改 `qa_records`/`chunks`；新请求读取新值。
- 参数类型/范围校验；`status` 保持 `candidate/confirmed/team_reviewed` 口径。

### 5.7 Sprint 3 评测脚本

`backend/scripts/evaluate.py`：

- 输入：`backend/tests/fixtures/qa_eval.jsonl`（30~50 条，字段 `question/expected_chunk_ids/course_id`）。
- 指标：hit@1、hit@3、拒答准确率、引用正确率、TTFT p50/p95。
- 输出：`reports/eval-YYYYMMDD.json` + 控制台摘要；不得写入 `data/app.db` 业务表。
- 评测只读，不修改生产数据。

### 5.8 Docker

- `Dockerfile`：Python 3.12-slim，安装 `backend/requirements.txt`，启动 `uvicorn app.main:app --host 0.0.0.0 --port 8000 --app-dir backend`。
- `docker-compose.yml`：`api` 服务 + `data/` 卷；SQLite 单实例；可选 MySQL 注释。
- `.dockerignore`：排除 `.git`、`data/`、`storage/`、`__pycache__`、`*.db`、`.env`。

### 5.9 Sprint 拆分

| Sprint | 本任务范围 | 验收 |
|---|---|---|
| Sprint 1（D1~D4） | `Base.metadata.create_all()` + `seed.py`、`AuditService`、`NotificationPort` 空适配器、CI、FAQ 表/接口骨架 | 11 表建好；seed 22 Chunk + 22 Chroma；health 200 |
| Sprint 2（D5~D9） | FAQ 匹配、未命中处置、看板 5 项、参数/审计接口、可选通知/反馈 | 教师可维护 FAQ/处置未命中；看板 5 项正确；参数仅新请求生效 |
| Sprint 3（D10~D14） | `evaluate.py`、Dockerfile/docker-compose、CI 加固、测试数据归档 | 评测报告生成；Docker 一键启动；pytest/CI 通过 |

> **优先合入节奏（关键）**：Sprint 1 的 D1~D2，本任务必须先实现 `AuditService` 真实类并合并入 `main`，供 TASK-01/02 调用；看板与未命中接口先基于 `seed.py` 已有数据编写查询，不阻塞其他三人。`AuditService` 合入前，TASK-01/02 可暂时使用 `ports.py` 的 `NullAuditAdapter` 进行本地开发，但合并前必须切换为真实 `AuditService`。

---

## 6. 一键复制给 AI Agent 的执行提示词（Prompt Template）

```text
你是小组 25 的平台工程师，负责 TASK-04，分支 feature/platform-ops。
仓库：https://github.com/gagachen51/smart_system.git
工作区：C:\Users\Duck\Desktop\专业

先阅读：
- 系统概要设计说明书.md 第 3.8、4.2~4.4、5.2、5.5、6.4 节
- docs/TEAM_WORKFLOW.md
- backend/app/models/、backend/app/schemas/dto.py
- backend/scripts/seed.py、backend/app/db.py、.github/workflows/ci.yml

任务：维护数据底座与运营接口：FAQ、未命中、看板 5 项、参数、审计；维护 seed/CI/评测/Docker。

必须遵守：
1) 11 张核心表不随意增表；notifications/feedbacks 为 P1 可选后置；P2 不建表；
2) 看板只统计总提问数、命中率、拒答率、未命中热点词、资料数量；不实现评价/低分关注/引用排行；
3) 审计统一 AuditService.write；通知 P0 空适配器，不写 notifications 表；
4) 从 backend/app/services/ports.py 导入 AuditPort/NotificationPort，禁止重定义同名协议；
5) FAQ 关键词全匹配优先，命中不扣配额；未命中复用 qa_records；
6) 参数变更按 BR-14 仅对新提问/新语料生效；
7) seed.py 可重复执行，重建 SQLite + Chroma 22 个切片；
8) Sprint 1 D1~D2 优先实现 AuditService 真实类并合入 main；看板/未命中先基于 seed 数据查询，不阻塞其他三人；
9) CI 在 push/PR 到 main 时跑 node tests + pytest（无后端用例则跳过）；
10) 不修改需求文档、attachments/、prototype/；不提交 .db/chroma/.env；不开发 P2。

交付：
- backend/app/api/faqs.py、dashboard.py、admin.py
- backend/app/services/audit_service.py、notification_port.py、faq_service.py、unanswered_service.py、dashboard_service.py、param_service.py
- backend/app/repositories/faqs.py、dashboard.py、params.py、audit_logs.py
- backend/scripts/evaluate.py、backend/scripts/export_openapi.py（复用/维护）
- backend/tests/test_faq.py、test_dashboard.py、test_params_audit.py、test_seed_smoke.py
- Dockerfile、docker-compose.yml、.dockerignore
- 路由与 Pydantic DTO 完成后，由 FastAPI 自动生成 /openapi.json；归档时运行 export_openapi.py；禁止手工修改 docs/api/openapi.yaml

完成后运行 seed + pytest，报告修改文件、测试结果、未完成项。
```

---

## 7. Git 分支开发、本地测试与 PR 规范

```bash
git clone https://github.com/gagachen51/smart_system.git
cd smart_system

git checkout main
git pull --ff-only origin main
git checkout feature/platform-ops
git rebase main

python -m pip install -r backend/requirements.txt
python backend/scripts/seed.py

python -m compileall -q backend
pytest backend/tests -q

git status
git add backend/app backend/scripts backend/tests Dockerfile docker-compose.yml .dockerignore
git commit -m "feat(platform): add FAQ, dashboard, params, audit, evaluation and docker"
git push origin feature/platform-ops

# GitHub PR: base main <- feature/platform-ops
# 关联 FR-42/43/61/62/69/71/72、BR-14、PR-12/13/15、NFR-08/09
# 至少 1 名非作者 Review；CI 通过后 Squash merge
```

PR 检查：未改需求文档/附件/prototype；未提交 `.db`/`chroma`/`.env`；未开发 P2；看板 5 项口径正确；审计/通知统一接口；测试通过。
