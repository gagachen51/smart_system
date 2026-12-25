# 团队并行开发工作流（Phase 0 冻结基线）

> **历史基线说明**：当前仓库已演进至 `app v11`（React SPA + Qdrant + AI 作业/讲稿），4 条并行分支与经典脚本前端的协作约定为 Phase 0 历史阶段记录，未随 `1e7f874` 合并后的现行主线更新；现行架构与测试以根目录《系统架构设计报告.md》《测试报告.md》为准。

本文件是 Phase 0 之后的并行开发协作规范。4 条功能分支均从最新 `main` 重切；开发前先读 [基线对齐 ADR](ADR-001-baseline-alignment.md) 与本分支任务书。

## 1. 任务书索引

| 任务 | 功能分支 | 当前主责 | 任务书 |
|---|---|---|---|
| `TASK-01` 认证越权复核 + 资料异步入库/DT-04 下架 | `feature/auth-doc-pipeline` | 陈景标 | [TASK-01-auth-doc-pipeline.md](tasks/TASK-01-auth-doc-pipeline.md) |
| `TASK-02` 检索问答、POST SSE、配额与纠错闭环 | `feature/rag-qa-engine` | 沈家炜 | [TASK-02-rag-qa-engine.md](tasks/TASK-02-rag-qa-engine.md) |
| `TASK-03` 原生前端 SSE、交互修复与错误态 | `feature/web-frontend` | 陈高阳 | [TASK-03-web-frontend.md](tasks/TASK-03-web-frontend.md) |
| `TASK-04` FAQ、未命中、看板 5 指标、参数与交付脚本 | `feature/platform-ops` | 刘建修 | [TASK-04-platform-ops.md](tasks/TASK-04-platform-ops.md) |

旧骨架与旧文档保存在备份分支 `archive/old-scaffold-b35699f`（指向 `b35699f`），只用于追溯，不再作为开发分支基线。

## 2. 分支目录与基线

- 主分支：`main`（`4e533fa` + Phase 0 冻结提交）。
- 单顶层包：`src/smart_system/core/`（内核：配置、认证、数据库、HTTP、审计等）与 `src/smart_system/app/`（应用：domain、storage、api、service、web、integrations）。
- 认证与路由：保留 `pbkdf2_sha256` + HttpOnly 会话 Cookie + CSRF 双提交（绝对 8h / 空闲 30min），统一 `/api` 前缀。
- 前端：经典脚本挂载到 `SEApp`（`src/smart_system/app/web/` + `core/web/core.js`），不使用打包框架。
- 测试基线：`python -m pytest -q`（59 项）、`node --test tests/*.cjs`（8 项）、`node --test prototype/tests/*.cjs`（64 项）、`python -X utf8 scripts/verify_release.py`（`RESULT=PASSED`）。

## 3. 防冲突规则（必须遵守）

1. **只改自己任务书的 Writable 清单**：四份任务书已按文件拆分，不跨任务修改。
2. **共享文件已冻结，禁止分支私改**：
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
3. **契约变更必须先提协调 PR**：任何端口签名、表结构/迁移、路由前缀、错误码、`system_params` 白名单或默认参数、`container.py` 装配插槽的变更，先开协调 PR 更新 ADR/任务书/测试，经确认后再同步到各分支；禁止在功能分支里私自变更后直接合并。
4. **路由挂槽已固定**：`corrections.py` 归 TASK-02；`faqs.py`、`platform_ops.py` 归 TASK-04；已由 `app/api/app.py` 统一挂载 `/api`，后续只在各自文件加接口，不改 `app.py`。
5. **迁移只追加**：数据库迁移按 `(component, version)` 版本化；已执行版本（`core` v1、`app` v1/v2/v3）不可修改，只能追加新版本。
6. **审计唯一入口**：`core/audit.py` 的 `AuditWriter`；业务代码只调用注入的 `self.audit.write(...)`，禁止直接 `INSERT INTO audit_logs`。
7. **P2 一律不做**：信用分、申诉、双重封禁、学生评价/低分关注、抽检、多版本精确下架过滤，以及看板中的评价/低分关注/引用排行/零结果词排行；不得建 `notifications`/`feedbacks` 表或 `credit_score` 字段。
8. **只读归档不可动**：`需求规格说明书.md`、`A-需求分析质量验证报告.md`、`B-AI智能体使用验证报告.md`、`attachments/`、`prototype/`、`docs/ADR-001-baseline-alignment.md` 为只读证据；任何功能分支不得修改/移动/删除。
9. **禁止提交脏文件**：`*.db`、`*.db-wal`、`*.db-shm`、`data/chroma/`、`storage/documents/` 真实文件、真实 `.env`、任何真实 API Key；测试一律使用临时目录隔离数据库。
10. **同步与提交**：开工先 `git fetch origin && git pull --ff-only origin main`；提交前 `git fetch origin && git rebase origin/main` 并重跑测试；只 push 自己的 `feature/*` 分支，禁止直接 push `main`。

## 4. 标准并行节奏

1. 架构管理员在 `main` 保持 Phase 0 冻结面与 CI 绿。
2. 四名成员在各自 `feature/*` 分支按任务书实现，只改 Writable 文件，新增独立测试文件名（`tests/test_taskNN_*.py` / `.cjs`）。
3. 每个分支合入前必须通过：`python -m compileall -q src`、`python -m pytest -q`、`node --test tests/*.cjs`、`node --test prototype/tests/*.cjs`、`python -X utf8 scripts/verify_release.py`。
4. 合并顺序建议：TASK-01（资料/下架基础）→ TASK-02（问答/纠错/SSE）→ TASK-03（前端）→ TASK-04（平台/看板/运维）；每次合并后由管理员在 `main` 复跑全量测试并处理 `container.py` 的适配器替换（由管理员统一接线，避免多人同改）。
5. 合并后如契约变化，立即更新 `docs/ADR-001-baseline-alignment.md` 与 4 份任务书，再同步到未合并分支。

## 5. 验收与证据

- 每条需求/规则必须能对应到测试或手工验证步骤；PR 描述中粘贴真实测试输出（通过/失败/跳过）。
- 需求只读归档保持字节不变；`git diff b35699f -- 需求规格说明书.md A-需求分析质量验证报告.md B-AI智能体使用验证报告.md attachments prototype` 应为空（不产生差异）。
- 提交与 PR 自检项见各任务书第 8 节。
