# 系统架构设计

> 版本 0.2 · 阶段 4 设计基线 · 2026-12-17

> 历史基线说明：本文描述阶段 4（app v2，经典脚本前端）的设计。当前版本（app v10）的系统架构、模块划分、数据模型与部署形态见根目录《系统架构设计报告》（`../../系统架构设计报告.md`）与 [Agent 工作区与 RAG 架构](AGENT_RAG_ARCHITECTURE.md)。

```mermaid
flowchart LR
    Web[浏览器经典脚本] --> API[FastAPI 路由]
    API --> Auth[内核认证]
    API --> Engine[应用用例引擎]
    Engine --> Rules[纯规则]
    Engine --> Repo[SQLite 仓储]
    Engine --> Audit[内核审计]
    Auth --> DB[(SQLite)]
    Repo --> DB
    Audit --> DB
```

## 系统边界

`src/smart_system/core` 提供框架无关的数据库、认证、审计、配置及运行时。Web 依赖留在 `core/http`、`core/auth/routes.py` 和应用接口层。`app/domain` 定义课程、资料与问答对象、权限判定和纯规则，`app/storage` 实现 SQLite 适配，`app/service` 组装运行时，`app/api` 渲染 HTTP 响应。`app/web` 以经典脚本注册视图，使用共享 `SEApp` 进行请求。

阶段 4 不改变内核与既有课程模块的契约：新增用例放在 `app/domain/engine/` 的独立引擎（`management.py`、`documents.py`、`qa.py`），由 `app_engine.py` 的 `AppEngine` 与既有 `CourseEngine` 组合；新增仓储在 `app/storage/content_repository.py` 的 `AppRepository` 中与既有 `SqliteRepository` 组合；既有 `rules.py` 只追加规则函数与常量，不改既有 `can_view_course`。跨模块裁剪只改 `api/app.py` 的路由注册、`service/container.py` 的仓储/引擎装配和 `api/routes/courses.js` 的 `navLabel`。

## 数据模型与规则落点

| 组件 | 表 | 要点 |
|---|---|---|
| core v1 | `core_accounts`、`core_sessions`、`audit_logs`、`system_params`、`app_secrets` | 共用内核迁移。 |
| app v1 | `account_profiles`、`courses`、`course_members` | 课程目录与角色档案（阶段 3，未改动）。 |
| app v2 | `documents` | 课程资料：类型 `md`/`txt`、状态机 ST-02、正文与 `char_count`、上传者、原因、留存到期、发布/更新时间。 |
| app v2 | `chunks` | 切片：按空行分段、每段 ≤600 字；`(document_id, seq)` 唯一；随资料级联删除。 |
| app v2 | `qa_records` | 每次提问（含拒答）：问题、回答、`refused`、`score`、时间。 |
| app v2 | `qa_citations` | 引用快照：切片、资料标题、片段、得分、序号；随记录/切片级联删除。 |

仓储读取课程和调用者的原始成员关系与资料/切片；引擎在同一事务内取出角色档案、课程和成员关系并调用 `app/domain/rules.py` 的纯规则。查询按课程代码排序，整个结果使用同一事务快照。仓储不管理提交和角色授权。写用例统一走 `AuditWriter` 写审计；资料写操作、问答、名册导入都有一条审计记录。`AppError` 回滚事务，`Result.failure` 允许提交已写副作用（资料重试仍失败时保持 `process_failed` 即通过 `Result.failure` 返回 422 `PROCESS_FAILED`）。

## 阶段 4 用例与数据流

- **账号与课程管理**：管理员创建账号时，内核 `create_account` 与应用 `account_profiles` 在同一事务写入并写 `account.create` 审计；课程名册用 `course_members` 复合键，重复导入跳过、非法项整批拒绝（`ROSTER_INVALID`），教师只能操作本人授课课程。
- **课程资料**：上传（JSON：`title`、`doc_type`、`content`，不依赖 multipart）→ 校验 BR-14 → 切分为切片 → `pending_review`（切不出切片则 `process_failed`）；审核 `approve`/`reject`、下架 `offline`、重试 `retry`、按留存清理 `purge`，状态跃迁由纯规则 ST-02 判定；非管理员读取未发布资料返回 404（BR-13）。
- **检索与问答**：只取当前调用者可访问课程内 `status=published` 的切片（BR-16）；中文按二元切分、英文按单词切分，覆盖率 = 命中查询词数 / 查询词总数，阈值 0.34（BR-15）；低于阈值拒答且无引用；否则抽取式回答并保存最多 3 条引用快照与问答记录；历史只返回本人记录。检索与生成是本地确定性实现，外部模型/索引入口通过端口扩展（ADR-002）。

## 接口、故障和部署

- API 同源部署；认证复用 HttpOnly 会话 Cookie、CSRF 和首登改密机制。认证失败、访问受限和输入错误使用内核的统一错误信封。
- SQLite 使用 WAL、锁等待及 `BEGIN IMMEDIATE` 写事务。迁移按 `(component, version)` 记录，阶段 4 追加 `("app", 2, "course_content_and_qa")`，不修改既有 v1。
- 本阶段运行单进程，无后台作业或业务报表。资料处理为同步处理（上传即切分）；真实文件上传/解析与外部模型接入在后续切片的端口层扩展。
- [接口契约](API_CONTRACT.md)、[测试计划](../verification/TEST_PLAN.md)、[ADR-001](adr/ADR-001-stage3-foundation.md) 与 [ADR-002](adr/ADR-002-course-content-and-qa.md) 提供具体约束。部署命令见[技术文档](../DEPLOY_AND_OPS.md)。
