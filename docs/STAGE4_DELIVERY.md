# 阶段 4 交付说明（账号与课程管理、课程资料、检索问答、前端与验证）

> 本次交付对应阶段 3 之后的“后续工作衔接”4 项；不改动阶段 3 已交付的接口行为与迁移 v1。
> 分支：`feature/stage4-content-qa`；测试：pytest 59 项、Node 8 项；详见 `docs/verification/TEST_REPORT.md` 阶段 4 节。

## 1. 完成的工作（对应四块）

### 1.1 账号和课程管理
- 账号来源冻结为“本地内核账号 `core_accounts` + 应用角色档案 `account_profiles`”，两者在同一事务写入并写 `account.create` 审计；管理员创建账号未给密码时生成随机初始密码并强制改密（初始密码仅返回一次）。
- 管理员专属（PR-04）：`GET/POST /api/accounts`、`POST /api/courses`、`PUT /api/courses/{course_id}`、过期资料清理。
- 课程名册（BR-12）：
  - `GET/POST /api/courses/{course_id}/members`、`DELETE /api/courses/{course_id}/members?account_id=&relation=`；
  - `POST /api/courses/{course_id}/roster` 批量导入：1~200 条、原子校验（任一条非法整批 422 `ROSTER_INVALID`，`details.errors` 列出）、已存在关系跳过（重复执行幂等）；关系类型必须与账号业务角色一致；
  - 管理员管理全部课程（PR-04），授课教师只管理本人授课课程的名册与资料（PR-05，越权 403）。
- 交付文件：`app/domain/engine/management.py`、`app/domain/engine/access.py`（越权与可见性检查）、`app/api/routes/management.py`、`app/api/schemas_content.py`。
- 测试：`tests/test_management_api.py`（6 条）、`tests/test_seed_demo.py`（1 条）。

### 1.2 课程资料
- 新增 `app` v2 迁移：`documents`、`chunks`、`qa_records`、`qa_citations`（`storage/migrations.py` 追加 `Migration("app", 2, "course_content_and_qa")`，v1 未动）。
- 上传：`POST /api/courses/{course_id}/documents`（JSON：`title`、`doc_type`、`content`）；类型 `md`/`txt`、标题 1~120 字、正文 1~100000 字（BR-14）；按空行分段、每段 ≤600 字切分为切片；切不出切片时状态 `process_failed`。
- 状态机（ST-02）：`uploaded → processing → pending_review → published | rejected`；`process_failed` 可重试（`POST /api/documents/{id}/retry`，仍失败返回 422 `PROCESS_FAILED` 并保持 `process_failed`）；`published` 可下架（`POST /api/documents/{id}/offline`，原因必填）；驳回/下架原因必填 1~200 字（BR-18）；非法跃迁 409（`rule=ST-02`）。
- 审核：`POST /api/documents/{id}/review`（`decision=approve|reject`，驳回必填原因）。
- 可见性：未发布资料对非管理员不可见——列表只返回 `published`，按 id 读取未发布资料返回 404（BR-13）；可管理标记 `can_manage` 随列表返回。
- 留存：`retention_until = 创建时间 + 180 天`；管理员 `POST /api/documents/purge` 删除到期资料（级联删除切片与引用并写审计）。
- 交付文件：`app/domain/engine/documents.py`、`app/api/routes/documents.py`、`app/storage/content_repository.py`。
- 测试：`tests/test_documents_api.py`（5 条）与 `tests/test_content_rules.py`（规则单测）。

### 1.3 检索和问答
- 检索：`GET /api/courses/{course_id}/search?q=&top_k=`；只检索当前调用者可访问课程内 `status=published` 的切片（BR-16）；`q` 1~200 字、`top_k` 1~20（默认 5）；相关度 = 命中的查询词数 / 查询词总数（中文二元切分、英文按单词），按得分降序、`chunk_id` 升序。
- 问答：`POST /api/courses/{course_id}/qa`；`question` 1~500 字；覆盖率低于阈值 0.34（或无命中）时拒答且不写引用（BR-15）；否则抽取式作答并保存最多 3 条引用快照（标题、片段、得分）与问答记录；全部写审计。
- 历史：`GET /api/courses/{course_id}/qa/history?limit=`，只返回本人记录（1~50，默认 20），含引用。
- 本实现为本地确定性检索与抽取式作答，不依赖外部模型/向量库；外部模型与真实索引入口在引擎与纯函数之后预留（见 `docs/design/adr/ADR-002-course-content-and-qa.md`）。
- 交付文件：`app/domain/engine/qa.py`、`app/domain/rules.py`（追加规则函数与常量）。
- 测试：`tests/test_qa_api.py`（6 条）。

### 1.4 前端和验证
- 前端（经典脚本，沿用会话 Cookie 与 CSRF，未引入构建）：
  - 新视图 `app/web/views/documents.js`：课程选择、资料列表与状态标签、上传表单（仅 `can_manage` 显示）、重试/通过/驳回/下架操作（含原因输入）；**点击资料卡片、标题或“查看正文”可展开/收起正文**（`GET /api/documents/{id}`，未发布资料对非管理员仍按 BR-13 返回 404），学生可点击已发布讲义直接阅读正文；`index.html` 对 `documents.js`、`workspace.css` 加版本参数 `?v=3` 防止旧缓存。
  - 新视图 `app/web/views/qa.js`：课程选择、资料检索、课程提问、检索结果/回答与参考来源卡片。
  - `index.html` 加入 `#nav` 与两个脚本标签；`boot.js` 改为 `core.start({home:'courses'})` + `core.refresh()` 渲染视图；`views/courses.js` 增加 `navLabel`；`workspace.css` 追加样式。
- 演示数据：`scripts/seed_demo.py` 在原有 2 门 `DEMO-` 课程之上追加 3 个演示账号（`demo-teacher`/`demo-student`/`demo-student-2`，密码 `Passw0rd!`）、3 条成员关系、3 份资料（2 份已发布、1 份待审核）和 6 个切片；可重复执行（第二次新增 0）。
- 文档：`docs/requirements/SRS.md`（版本 0.2，新增 FR-04~06、数据字典、规则 PR-04/PR-05/BR-12~BR-18/ST-02、NFR-05、追踪矩阵、已冻结事项）、`docs/design/API_CONTRACT.md`（阶段 4 接口与错误码）、`docs/design/SDD.md`（v0.2，数据模型与用例数据流）、`docs/design/DATA_MODEL.md`（数据库位置与 13 张表：字段、约束、级联、迁移、安全、留存清理、备份与重置）、`docs/design/adr/ADR-002-course-content-and-qa.md`（新增）、`docs/verification/TEST_PLAN.md`、`docs/verification/TEST_REPORT.md`（阶段 4 实测结果与问题处理记录）、`docs/DEPLOY_AND_OPS.md`、`docs/HANDOFF.md`、`docs/README.md`、根 `README.md`、`CHANGELOG.md`。
- 测试：`tests/frontend_content.test.cjs`（5 条，Node）；`tests/support/frontend_harness.cjs` 加载列表加入两个新视图。

## 2. 验证结果（实测）

| 检查 | 命令 | 结果 |
|---|---|---|
| 后端全量 | `python -m pytest -q` | **59 passed**（基线 33 + 新增 26），1 条依赖弃用警告 |
| 前端 | `node --test --test-isolation=none tests/frontend.test.cjs tests/frontend_content.test.cjs` | **8 passed**（基线 3 + 新增 5） |
| 发布自检 | `python -X utf8 scripts/verify_release.py --allow-missing-node` | `RESULT=PASSED_WITH_SKIPPED`（本沙箱 Node 子进程受限故跳过；pytest 59、init-db 两次幂等、init-admin、doctor、备份/恢复演练、开发库未动） |
| HTTP 烟测 | 临时库 `run.py serve` + 烟测脚本 | 首页含新脚本与导航、静态资源 200；首登改密→创建账号/课程/名册→上传审核→学生检索、问答（2 条引用）、拒答、历史；`SMOKE_OK=true`；`/openapi.json` 路径 2 → 18 |
| 演示种子 | `seed_demo.py` 两次 | 首次 `DEMO_ACCOUNTS_READY=3`、`DEMO_DOCUMENTS_READY=3`、`DEMO_CHUNKS_READY=6`；第二次资料与切片均为 0 |

## 3. 对既有文件的最小改动（接线/追加）

| 文件 | 改动 | 原因 |
|---|---|---|
| `src/smart_system/app/api/app.py` | 路由元组追加 `management`、`documents`、`qa` 三个 router | 暴露阶段 4 接口 |
| `src/smart_system/app/service/container.py` | 仓储/引擎工厂换成 `AppRepository`/`AppEngine`（组合既有 `SqliteRepository`/`CourseEngine`） | 装配阶段 4 用例 |
| `src/smart_system/app/storage/migrations.py` | 追加 `app` v2 迁移 | 新表 |
| `src/smart_system/app/domain/rules.py` | 追加阶段 4 规则函数与常量 | 规则集中落点（既有 `can_view_course` 未动） |
| `src/smart_system/app/web/index.html`、`boot.js`、`workspace.css`、`views/courses.js` | 导航节点、两个视图脚本、样式；`courses.js` 加 `navLabel`；`boot.js` 用 `core.start/refresh` | 前端接入新视图 |
| `scripts/seed_demo.py` | 追加演示账号/成员/资料 | 演示数据 |
| `tests/support/frontend_harness.cjs`、`tests/test_migrations_audit.py` | 加载列表 +2；迁移期望版本 `app:1→app:2` | 适配新增视图与迁移 |

未改动：`core/*`、`api/app.py` 与 `api/routes/courses.py` 的既有接口、`domain/engine/courses.py`、`storage/repository.py`、`auth` 相关、阶段 3 迁移 v1、既有测试断言（除迁移版本期望）。

## 4. 未决事项（不影响本期）

- 真实语料授权与留存策略、真实 Embedding/LLM 供应商与配额口径：仍需项目负责人确认。
- 文件二进制上传（PDF/Word）与解析、后台处理队列：本期为 JSON 文本 + 同步切分，后续可在端口层扩展。
- 每日配额（BR-03 类）、纠错闭环等 P2 功能：本期不做。
