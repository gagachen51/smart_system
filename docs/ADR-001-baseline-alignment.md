# ADR-001 开发基线对齐说明（Phase 0）

> **历史基线说明**：当前仓库已演进至 `app v11`（React SPA + Qdrant 混合检索 + AI 作业/讲稿）；`1e7f874` 合并覆盖后，本文冻结的 15 表、4 条并行分支与经典脚本前端等条款已不再约束现行代码，仅保留作 Phase 0 历史阶段记录。现行口径见根目录《系统架构设计报告.md》《测试报告.md》与 [docs/README.md](README.md)。

> **文档优先级（最高约束）**
> 1. `需求规格说明书.md`、`A-需求分析质量验证报告.md`、`B-AI智能体使用验证报告.md`、`attachments/`、`prototype/` 仅作**只读历史归档**，不再直接作为并行开发验收契约，任何功能分支不得修改、移动或删除。
> 2. 所有开发 Agent 必须以本 `ADR-001` + `docs/tasks/TASK-01~04.md` 为实现契约；旧归档与当前契约冲突时，以本 ADR + 任务书为准。
> 3. 任何端口签名、迁移、路由前缀、错误码、参数白名单或共享装配变更，必须先提协调 PR 并同步更新本 ADR 与任务书，经确认后才能合入。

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
| 认证 | 旧 SRS v1.0 正文为 CAS 统一身份认证 + 会话 30min 无操作失效；旧骨架/任务书约定本地账号 + 24h 单令牌 | `pbkdf2_sha256`（`core/security.py`）+ HttpOnly 会话 Cookie + CSRF 双提交 | 保留当前已验证实现；绝对有效期 8h、空闲 30min（`core/config.py`）；CAS 对接不在本期范围 |
| 路由前缀 | 旧 SRS v1.0 正文未规定前缀；旧骨架/任务书约定 `/api/v1` | 统一 `/api`（`core/http/app.py` 在挂载时添加 `prefix="/api"`） | 写请求需 `X-CSRF-Token`；登录接口豁免 CSRF |
| 响应信封 | 旧文档为其他字段结构 | 成功 `{"ok":true,"data":...,"message":"..."}`；失败 `{"ok":false,"error":{"code","message","rule","details"}}` | 新接口全部沿用当前信封 |
| 前端 | 旧版独立前端目录 | 经典脚本挂载到 `SEApp`（`src/smart_system/app/web/` + `core/web/core.js`），同源 Cookie/CSRF | 不引入打包框架；SSE 用 `fetch()+ReadableStream` |
| 数据库表 | 旧骨架 11 张核心表 | 当前 15 张表：`core_accounts`、`core_sessions`、`audit_logs`、`system_params`、`app_secrets`、`schema_migrations`、`account_profiles`、`courses`、`course_members`、`documents`、`chunks`、`qa_records`、`qa_citations`，以及 Phase 0 新增 `corrections`、`faqs` | 不建 `notifications`、`feedbacks`、`credit_score` 等 P2 表/字段 |

## 3. 规则编号与口径差异

| 主题 | 旧版定稿文档口径 | 当前 `docs/requirements/SRS.md`（v0.2）与代码口径 | 执行约定 |
|---|---|---|---|
| 下架/驳回必填原因 | 旧编号 `BR-09` | `BR-18`（`documents.py` 校验，`rule="BR-18"`） | 统一使用 `BR-18`；缺字段、纯空白、超过 200 字均由引擎返回 `422` 且 `error.rule="BR-18"`；下架/纠错并发继续使用 `DT-04` |
| 资料上传字段校验 | 旧 FR-21/22（未单列规则编号） | `BR-14`（`DocumentEngine` 校验，`rule="BR-14"`） | `BR-14` 专用于资料上传字段校验，不得复用于参数生效 |
| 参数生效口径 | 旧编号 `BR-14`（仅对新请求/新语料生效） | 现行 SRS v0.2 的 `BR-14` 已改为资料上传校验；Phase 0 已建参数表与迁移 | 统一使用新编号 **`BR-22`**（对应旧 `BR-14`，仅作历史追溯）；由 TASK-04 提供参数接口、TASK-02 按请求读取 |
| 每日配额与 FAQ 免扣 | 旧编号 `BR-03`（每日 20 次、FAQ 免扣、拒答计入） | Phase 0 在 `account_profiles` 增加 `quota_date`/`quota_used`，`system_params` 增加 `daily_quota=20` | 统一使用新编号 **`BR-23`**（对应旧 `BR-03`，仅作历史追溯）；由 TASK-02 实现原子扣减（FAQ 命中不扣、拒答计入） |
| 提问长度与注入拦截 | 旧编号 `BR-04`（≤1000 字 + 注入拦截） | 当前 `rules.MAX_QUESTION_CHARS = 500`，`system_params.question_max_len=500` | 统一使用新编号 **`BR-24`**（对应旧 `BR-04`，仅作历史追溯）；TASK-02 流式前置校验返回 `rule="BR-24"` |
| 拒答阈值 | 旧文档候选默认 0.55（含边界） | 当前 `rules.REFUSAL_THRESHOLD = 0.34`，且现有测试依赖 0.34 | Phase 0 在 `system_params` 初始化 `sim_threshold=0.34` 暂存待校准，不改默认值；判定仍为 `score >= 阈值` 作答、低于阈值拒答；后续通过 `system_params` 白名单调整 |
| 切片参数 | 旧文档候选 800/500/50 | 当前 `rules.CHUNK_CHARS = 600`，`system_params` 初始化 `chunk_size=600`、`chunk_min=50`、`chunk_overlap=50` | 保持现有切片测试；后续按参数表读取 |
| 纠错与 FAQ | 旧文档已有业务描述 | Phase 0 新增 `corrections`、`faqs` 表与 `qa_records`/`documents` 扩展列 | 分配至 TASK-02（纠错闭环与读取、关闭）、TASK-04（FAQ 维护与看板/参数） |
| 审计入口 | 旧文档统一服务入口 | `core/audit.py` 的 `AuditWriter.write` 为唯一 `INSERT INTO audit_logs` 入口 | 业务模块只调用注入的 `self.audit.write(...)`；不得直接写表 |
| 通知 | 旧文档通知端口 | P0 使用 `NullNotificationAdapter`，只写应用日志 | 禁止创建/写入 `notifications` 表；站内真实通知通道明确降为后续 |

> **规则编号收口（与 `TASK-01~04` 一致）**
> - 现行 `docs/requirements/SRS.md` v0.2 原有编号（`BR-11`~`BR-18`、`PR-01`~`PR-05`、`ST-01`/`ST-02`）保持不变；其中 `BR-14` 仅用于资料上传字段校验，`BR-18` 仅用于驳回/下架原因必填。
> - **`BR-22`**：系统参数变更仅对新提交提问/新入库语料生效（替代旧编号 `BR-14` 的参数生效口径）。
> - **`BR-23`**：每日提问配额与 FAQ 命中免扣、拒答计入（替代旧编号 `BR-03`）。
> - **`BR-24`**：提问长度上限与注入拦截（替代旧编号 `BR-04`）。
> - 下架/纠错并发继续使用 `DT-04`；下架/驳回原因错误统一返回 `rule="BR-18"`。
> - 现行 `docs/requirements/SRS.md` v0.2 中“本期不含配额、纠错闭环”属于阶段 0–4 历史范围；本期并行迭代按本 ADR + `TASK-01~04` 补齐配额、FAQ 与纠错闭环。

### 3.1 默认值冻结与参数校准

- 保留 `system_params` 当前默认值：`sim_threshold=0.34`、`question_max_len=500`、`daily_quota=20`、`chunk_size=600`、`chunk_overlap=50`（以及 `top_k=5`、`chunk_min=50`、`hybrid_vector_weight=0.6`、`hybrid_bm25_weight=0.4`、`correction_window_days=7`），不改动现有 59 条 pytest 测试基线。
- 检索阈值等参数后续可通过 TASK-04 的 `system_params` 白名单接口校准；变更按 `BR-22` 仅对新请求/新语料生效。

## 4. 明确降为后续 / 本期不做

### 4.1 本期明确降为后续（不纳入 `TASK-01~04` 开发）

- CAS 统一身份认证；
- PDF/Word/PPT 二进制文件上传解析（本期保持 JSON `md`/`txt`）；
- 站内真实通知表与通道（P0 仅 `NullNotificationAdapter` 写应用日志，不建/不写 `notifications` 表）；
- 收藏与问答软删除；
- 最近 2 轮 Query 改写（`qa_records.rewritten_query` 仅预留字段，本期不实现）；
- 问答记录 2 年留存策略（当前仅资料 180 天留存）；
- 看板扩展项：CSV 导出、引用排行、零结果词、7 日趋势、10 秒刷新、未处理纠错/无帮助率。

### 4.2 P2 红线（一律不实现）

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
