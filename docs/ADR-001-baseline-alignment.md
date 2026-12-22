# ADR-001 开发基线对齐说明（Phase 0）

- 状态：已接受（2026-12-22）
- 适用基线：`main` 提交 `4e533fa` 及其后的 Phase 0 冻结改动
- 归档参考：备份分支 `archive/old-scaffold-b35699f`（指向 `b35699f`，保留旧骨架与旧文档完整可追溯记录）

## 1. 背景与决策

`main` 在 `9cdb6b6` 起采用单顶层包 `src/smart_system/` 的阶段 0–4 实现，已有 59 条 pytest 与 8 条 Node 测试通过；旧需求文档、附件和原型来自 `b35699f` 的基线。Phase 0 决定：

**保留 `main` 已验证底座，不推倒重写；恢复只读归档；冻结共享端口、迁移、路由挂槽、容器插槽与参数口径，供 4 条功能分支并行开发。**

## 2. 目录与基础约定差异对照

| 主题 | 旧版定稿文档 / 旧骨架 | 当前 `main` 执行基线 | 说明 |
|---|---|---|---|
| 目录结构 | 旧版分目录骨架 | 单顶层包 `src/smart_system/core/` + `src/smart_system/app/` | 新功能只写入 `src/smart_system/`、`scripts/`、`tests/` 与指定文档 |
| 认证 | 旧文档为 bcrypt + 24h 单令牌 | `pbkdf2_sha256`（`core/security.py`）+ HttpOnly 会话 Cookie + CSRF 双提交 | 保留当前已验证实现；绝对有效期 8h、空闲 30min（`core/config.py`） |
| 路由前缀 | 旧文档为旧版前缀 | 统一 `/api`（`core/http/app.py` 在挂载时添加 `prefix="/api"`） | 写请求需 `X-CSRF-Token`；登录接口豁免 CSRF |
| 响应信封 | 旧文档为其他字段结构 | 成功 `{"ok":true,"data":...,"message":"..."}`；失败 `{"ok":false,"error":{"code","message","rule","details"}}` | 新接口全部沿用当前信封 |
| 前端 | 旧版独立前端目录 | 经典脚本挂载到 `SEApp`（`src/smart_system/app/web/` + `core/web/core.js`），同源 Cookie/CSRF | 不引入打包框架；SSE 用 `fetch()+ReadableStream` |
| 数据库表 | 旧骨架 11 张核心表 | 当前 15 张表：`core_accounts`、`core_sessions`、`audit_logs`、`system_params`、`app_secrets`、`schema_migrations`、`account_profiles`、`courses`、`course_members`、`documents`、`chunks`、`qa_records`、`qa_citations`，以及 Phase 0 新增 `corrections`、`faqs` | 不建 `notifications`、`feedbacks`、`credit_score` 等 P2 表/字段 |

## 3. 规则编号与口径差异

| 主题 | 旧版定稿文档口径 | 当前 `docs/requirements/SRS.md`（v0.2）与代码口径 | 执行约定 |
|---|---|---|---|
| 下架/驳回必填原因 | 旧编号 `BR-09` | `BR-18`（`documents.py` 校验，`rule="BR-18"`） | 统一使用 `BR-18`；缺字段、纯空白、超过 200 字均由引擎返回 `422` 且 `error.rule="BR-18"` |
| 拒答阈值 | 旧文档候选默认 0.55（含边界） | 当前 `rules.REFUSAL_THRESHOLD = 0.34`，且现有测试依赖 0.34 | Phase 0 在 `system_params` 初始化 `sim_threshold=0.34` 暂存待对齐，不在 Phase 0 改默认值；判定仍为 `score >= 阈值` 作答、低于阈值拒答；后续通过 `system_params` 白名单调整 |
| 每日配额 | 旧文档 `BR-03` | Phase 0 在 `account_profiles` 增加 `quota_date`/`quota_used`，`system_params` 增加 `daily_quota=20` | 由 TASK-02 实现原子扣减（FAQ 命中不扣、拒答计入） |
| 问题长度上限 | 旧文档为 1000 字 | 当前 `rules.MAX_QUESTION_CHARS = 500`，`system_params.question_max_len=500` | 保留当前测试口径；运行期以 `system_params.question_max_len` 为准 |
| 切片参数 | 旧文档候选 800/500/50 | 当前 `rules.CHUNK_CHARS = 600`，`system_params` 初始化 `chunk_size=600`、`chunk_min=50`、`chunk_overlap=50` | 保持现有切片测试；后续按参数表读取 |
| 纠错与 FAQ | 旧文档已有业务描述 | Phase 0 新增 `corrections`、`faqs` 表与 `qa_records`/`documents` 扩展列 | 分配至 TASK-02（纠错闭环与读取、关闭）、TASK-04（FAQ 维护与看板/参数） |
| 审计入口 | 旧文档统一服务入口 | `core/audit.py` 的 `AuditWriter.write` 为唯一 `INSERT INTO audit_logs` 入口 | 业务模块只调用注入的 `self.audit.write(...)`；不得直接写表 |
| 通知 | 旧文档通知端口 | P0 使用 `NullNotificationAdapter`，只写应用日志 | 禁止创建/写入 `notifications` 表 |

## 4. P2 范围（一律不实现）

以下内容在 Phase 0 与 4 份任务书中均明确排除：

- 信用分、申诉、双重 3 次封禁；
- 学生评价、低分关注列表；
- 抽检、多版本精确下架过滤；
- 评价/低分关注/切片引用排行/零结果词排行等看板扩展指标；
- `notifications`、`feedbacks`、`credit_score` 表或字段。

## 5. 只读归档声明

以下文件/目录为需求验证与评审证据，**自本 ADR 生效后只读，任何功能分支不得修改、移动或删除**：

- `需求规格说明书.md`
- `A-需求分析质量验证报告.md`
- `B-AI智能体使用验证报告.md`
- `attachments/`
- `prototype/`（含 `prototype/tests/`，回归基线 64 项）
- 本文件 `docs/ADR-001-baseline-alignment.md`

如需更新需求或规则，只更新 `docs/requirements/`、`docs/design/` 与 `docs/tasks/` 下的新基线文档，并同步 ADR 说明，不得改动只读归档原件。

## 6. Phase 0 已冻结共享面

- `src/smart_system/app/domain/ports.py`：`CourseRepository`、`RetrievalIndexPort`、`AuditPort`、`NotificationPort`、`FaqReadPort`、`CorrectionClosePort` 及默认 Null 适配器；方法签名禁止分支擅自修改。
- `src/smart_system/app/storage/migrations.py`：`app` v3 迁移，只追加不修改历史 v1/v2。
- `src/smart_system/app/service/container.py`：装配插槽 `retrieval_index`、`notifications`、`faq_reader`、`correction_closer` 与启动恢复入口 `app/service/startup.py`。
- `src/smart_system/core/http/app.py` / `core/config.py`：CORS 默认允许 `http://127.0.0.1:8080`、`http://localhost:8080`；路由仍由 `src/smart_system/app/api/app.py` 统一挂载 `/api` 前缀。
- 占位路由：`app/api/routes/corrections.py`（TASK-02）、`faqs.py`（TASK-04）、`platform_ops.py`（TASK-04）。
- 参数白名单与默认值：`app/domain/rules.py` 的 `PARAM_DEFAULTS` 与迁移初始化保持一致。
- 原因校验入口：`app/api/schemas_content.py` 只做宽校验，`app/domain/engine/documents.py` 统一返回 `422 rule="BR-18"`。

**变更纪律**：任何共享文件、端口签名、表结构、路由前缀或默认参数的变更，必须先提交协调 PR 并同步更新本 ADR、4 份任务书与测试；禁止在功能分支内私自修改后直接合并。
