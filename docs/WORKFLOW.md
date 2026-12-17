# 通用软件工程工作流（阶段 0–6）

> 适用对象：使用 `se_project_template` 启动的新项目及与 AI 协作的推进过程。
>
> 模板文件位于 `docs/templates/`；进入对应阶段后复制到项目正式文档位置并填写。
>
> 事实优先级、文档分层与冲突处理以 [`docs/文档体系与口径.md`](文档体系与口径.md) 为准，本文只定义推进顺序、工程约束与协作门禁。

## 1. 阶段 0–6 总览

| 阶段 | 核心动作 | 对应模板 / 产物路径 | 通过门槛 |
|---|---|---|---|
| 0. 立项与约束冻结 | 填写启动单；确定项目名、包名、环境变量前缀、角色键与功能开关；明确范围、非目标、交付形态、时间与验收口径；多人项目补充分工和共享文件规则 | `PROJECT_KICKOFF.md`；`project.json`；可选 `docs/templates/COLLAB_PLAN.md`（复制为正式协作计划） | 范围、角色、技术约束、交付形态和验收口径经人工确认；未决项进入“待确认清单”；未开始写业务代码 |
| 1. 需求分析与原型验证 | 编写 SRS；给功能需求、业务规则、权限规则、非功能需求编号；整理用例、状态转换、数据字典与权限矩阵；做可点击原型或场景走查；记录 AI 使用与人工确认 | `docs/templates/SRS.md`；`docs/templates/REQ_VALIDATION.md`；`docs/templates/AI_USAGE_VERIFICATION.md`（按实际使用 AI 的情况） | 每条需求可测试；规则有编号和验收口径；场景/原型走查完成；未决问题有负责人；需求基线经人工确认后冻结 |
| 2. 系统设计 | 设计分层、模块边界、数据模型、接口契约、错误模型、事务与并发、安全与部署；记录关键架构决策；制定测试计划 | `docs/templates/SDD.md`；`docs/templates/API_CONTRACT.md`；`docs/adr/ADR-000-template.md`（按需新建 ADR）；`docs/templates/TEST_PLAN.md` | 接口、数据模型、权限矩阵与规则落点冻结；跨模块契约明确；非功能需求有验证方式；接口与规则不重复实现 |
| 3. 骨架搭建 | 模板已内置通用底座，重点不是重写内核：执行 `scripts/init_project.py` 生成项目；调整 `project.json` 的功能开关与角色；替换示例实体 `Item`；跑通最小纵向切片 | `scripts/init_project.py`；`project.json`；`src/<package>/`；`tests/`；`docs/templates/SRS.md` 与 `SDD.md` 的项目裁剪版 | 新环境可 `init-db`、`init-admin`、`doctor`、启动；连续两次 `init-db` 幂等；最小纵向切片有规则、接口、视图与测试；示例实体残留已清理 |
| 4. 核心编码 | 按业务上下文做垂直切片：模型 → 参数 → 纯规则 → 端口 → 仓储 → 引擎 → 薄路由 → 视图 → 测试；每个切片独立可验收 | `src/<package>/app/domain/`、`storage/`、`api/routes/`、`web/views/`；追加 `storage/migrations.py`；对应测试 | 规则测试、用例/事务测试、接口契约测试通过；路由无业务规则；仓储不判权限、不提交事务；迁移只追加；文档与规则编号同步 |
| 5. 测试与验收 | 执行规则、引擎、存储、接口契约、权限、安全、并发、集成、前端视图与交付测试；修复缺陷并回归；整理需求追踪与验收证据 | `docs/templates/TEST_REPORT.md`；`docs/templates/ACCEPTANCE_SUMMARY.md`；`tests/`；`scripts/verify_release.py` | 全量测试基线通过；跳过项有明确原因与退出策略；P0/P1 问题关闭或有接受人；验收场景逐条有证据；开发库未被测试污染 |
| 6. 部署交付与复盘 | 编写部署与运维手册；完成备份与恢复演练；运行发布自检；整理变更记录、已知限制与交接材料；复盘可复用资产 | `docs/templates/DEPLOY_AND_OPS.md`；`scripts/backup.py`；`scripts/verify_release.py`；`CHANGELOG.md`；`README.md` | 全新环境可初始化并启动；备份可恢复且完整性检查通过；`verify_release.py` 通过或跳过项有明确策略；文档与代码、测试一致；完成交付确认 |

### 阶段 3 的最小执行顺序

```bash
python scripts/init_project.py ../new_project \
  --name "New Project" \
  --package new_project \
  --env-prefix NEW

cd ../new_project
python run.py init-db
python run.py init-db
python run.py init-admin
python run.py doctor
python -m pytest -q
```

- 先按阶段 0–2 的产物调整 `project.json` 的 `features` 与 `roles`，不要在未冻结规则前扩展实体。
- `Item` 只是贯穿示例，不是业务约束：按 `docs/templates/SRS.md` 与 `SDD.md` 替换模型、规则、引擎、迁移、仓储、路由、视图与测试。

## 2. 不可妥协的工程约束

1. **单顶层包**：源码只使用 `src/<package>/core/` 与 `src/<package>/app/`，避免顶层 `import core` / `import app` 冲突；`run.py` 直接运行并把 `src/` 加入 `sys.path`。
2. **内核无 Web 依赖**：`core/config.py`、`core/errors.py`、`core/types.py`、`core/logging_setup.py`、`core/security.py`、`core/db/`、`core/audit.py`、`core/params.py`、`core/reporting/` 不得导入 `fastapi`、`starlette`、`uvicorn`；Web 相关代码只放在 `core/http/` 与 `core/auth/routes.py`；`core/` 不反向导入 `app/`。该不变量由 `tests/test_architecture.py` 持续验证。
3. **路由薄、引擎厚、规则纯**：`app/api/routes/` 只做参数形状、身份依赖、事务依赖与响应渲染；用例编排在 `app/domain/engine/`（按上下文拆模块，不写单个巨石）；无 I/O、无系统时钟的判定放在 `app/domain/rules.py`。
4. **领域层注入 `Clock`**：领域用例通过 `core/types.py` 的 `Clock` 取得时间，不直接调用 `datetime.now()`；测试注入固定时钟。
5. **一用例一事务**：由 `AppContext.engine(write=...)` 开启事务并创建仓储与引擎；仓储方法不自行提交；跨多个写操作必须落在同一事务内。
6. **两种失败语义不可混用**：`AppError` 抛出异常并回滚事务，用于参数、权限、对象不存在等纯拒绝；`Result.failure` 正常返回并提交事务，按需保留已写入的审计、计数等副作用（HTTP 默认 409，可通过 `status_code` 指定）。统一响应载荷由 `core/http/responses.py` 渲染。
7. **迁移命名空间与幂等**：`schema_migrations` 使用 `(component, version)` 复合主键；`core` 与 `app` 版本互不冲突；已应用迁移不修改，只追加新版本；重复执行必须幂等。
8. **审计追加写**：审计写入通过 `core/audit.py` 的写入器完成；敏感字段递归脱敏；审计表通过 SQLite 触发器禁止 `UPDATE` / `DELETE`。
9. **前端零构建**：不引入 npm 构建或 ES Module；经典脚本按顺序挂载到单一全局命名空间 `SEApp`；`core/web/` 只保留通用静态资源（`core.js`、`charts.js`、`base.css`），页面入口是 `app/web/index.html`；Node 测试通过 `tests/support/frontend_harness.cjs` 按相同顺序加载脚本。

## 3. 按项目规模 / 类型的裁剪表

| 项目类型 | 启用阶段 | 模块与功能开关 | 最少必交文档 |
|---|---|---|---|
| 完整管理系统 | 0–6 全程 | `core` + `app` 全量；`features.auth`、`web`、`scheduler`、`reporting` 按需开启；启用权限、审计、导出与发布自检 | `SRS`、`SDD`、`API_CONTRACT`、`TEST_PLAN`、`TEST_REPORT`、`DEPLOY_AND_OPS`、`ACCEPTANCE_SUMMARY`、`README`；团队项目补 `COLLAB_PLAN` 与 ADR |
| 小体量课程 / 个人项目 | 0–6 可合并文档，但阶段门禁不省 | 保留 `core` 与最小 `app`；无定时任务可关闭 `scheduler`，无看板可关闭 `reporting`；不保留未使用模块 | 至少 `SRS`、`SDD`、`TEST_REPORT`、`DEPLOY_AND_OPS`、`README`；测试计划与验收摘要可并入测试报告 |
| 纯 CLI 工具 | 0–6，关闭 Web 交付 | `core` + 领域与 CLI；`features.web=false`，`auth` 可选，`scheduler`/`reporting` 不需要时关闭；不保留 `core/http/` 的运行依赖 | 至少 `SRS`、`SDD`、`TEST_REPORT`、`DEPLOY_AND_OPS`、`README`；接口契约可由 SDD 中的 CLI 契约替代 |
| 数据看板 | 0–6 | `core` + 数据模型 + `reporting` + 前端；`auth` 可选；`scheduler` 用于轻量刷新，重任务改用队列 | 至少 `SRS`、`SDD`、`TEST_REPORT`、`DEPLOY_AND_OPS`、`README`；指标口径写入 SRS/SDD，有 Web 接口时补 `API_CONTRACT` |
| 问答 / 知识库系统 | 0–6 | 全量内核 + 应用领域 + 外部集成适配；复用认证、限流、审计、导出；长任务与模型调用采用队列/适配器，不把重任务塞进单进程调度器 | 至少 `SRS`、`SDD`、`API_CONTRACT`、`TEST_REPORT`、`DEPLOY_AND_OPS`、`README`；使用模型时补 `AI_USAGE_VERIFICATION` |

无论采用哪种裁剪，**至少保留 `SRS`、`SDD`、`TEST_REPORT`、`DEPLOY_AND_OPS`、`README`**；文档模板均先取自 `docs/templates/` 并复制到项目正式文档位置填写。

## 4. 与 AI 协作的推进门禁

每个阶段都必须遵循：**AI 先产出 → 人工确认 → 才能进入下一阶段**。没有确认的规则、接口、数据模型不得直接写进代码。

| 阶段 | AI 必须先交付 | 人工确认点 |
|---|---|---|
| 0. 立项 | 启动单解读、假设与约束、待确认问题清单 | 范围、角色、非目标、技术边界、交付形态 |
| 1. 需求 | SRS 草案、规则/权限编号、用例与状态模型、验证/原型计划 | 规则口径、验收标准、需求基线是否冻结 |
| 2. 设计 | SDD、数据模型、API 契约、ADR、测试计划 | 模块边界、事务边界、接口与数据模型是否冻结 |
| 3. 骨架 | 生成项目、调整开关、最小纵向切片的真实运行结果 | 切片是否跑通、目录与模板约束是否一致 |
| 4. 编码 | 每个垂直切片的实现、测试与文档更新 | 规则、权限、事务与副作用是否符合已冻结设计 |
| 5. 测试 | 测试报告、缺陷与回归结果、验收证据 | P0/P1 是否关闭或有明确接受人，是否允许发布 |
| 6. 交付 | 部署运维文档、备份恢复演练、发布自检结果、CHANGELOG | 是否满足交付与运维交接条件 |

执行规则：

- 未确认的业务规则统一进入“待确认清单”（例如 SRS 的未决问题表），不得由 AI 自行猜测后实现。
- 每个阶段必须附上实际执行的测试命令与真实结果；没有运行的测试不得写成通过，失败和跳过必须写明原因与退出策略。
- 已冻结的规则、接口或数据模型需要变更时，先记录变更原因与影响，再更新 SRS/SDD/ADR 与测试，不得静默改口径。
- `scripts/verify_release.py` 是交付前的统一自检入口；`python -m pytest -q` 与 Node 测试结果以实际输出为准。

## 5. 参考与权威顺序

- **权威口径**：文档事实优先级、四层文档划分与冲突处理只以 [`docs/文档体系与口径.md`](文档体系与口径.md) 为准，本文不另立规则。
- **阶段模板**：`docs/templates/` 下的 `SRS.md`、`SDD.md`、`API_CONTRACT.md`、`TEST_PLAN.md`、`TEST_REPORT.md`、`DEPLOY_AND_OPS.md`、`ACCEPTANCE_SUMMARY.md`、`REQ_VALIDATION.md`、`AI_USAGE_VERIFICATION.md`、`COLLAB_PLAN.md`。
- **启动入口**：`PROJECT_KICKOFF.md`（人读）与 `project.json`（机器读）；架构决策模板位于 `docs/adr/ADR-000-template.md`。
- **历史归档**：`docs/history/` 只保留过程记录，不回填；当前事实仍按 `docs/文档体系与口径.md` 的顺序取信。
- **工程约束与命令**：实现边界见 `README.md` 与 `tests/test_architecture.py`；测试和发布入口见 `scripts/verify_release.py` 与 `CHANGELOG.md`。
