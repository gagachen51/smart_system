# 后续成员对接文档

> **当前版本（app v10）提示**：系统已从阶段 3/4 的经典脚本页面升级为「课程 Agent + React SPA + RAG 混合检索」版本。接手请优先阅读 [系统架构设计报告](../系统架构设计报告.md)、[测试报告](../测试报告.md) 与 [Agent 工作区与 RAG 架构](design/AGENT_RAG_ARCHITECTURE.md)；本页下方阶段 4 的记录为历史基线（其中"浏览器用经典脚本注册视图"等描述已不再适用，当前前端为 `frontend/` 下的 React SPA，构建到 `app/web/spa/`）。

## 接手入口

从 `main` 建功能分支。按 [README](../README.md) 启动本地服务，再用演示数据验证课程页和管理员首登改密。查阅 [系统架构设计报告](../系统架构设计报告.md)（当前架构）、[SRS](requirements/SRS.md)（阶段 1 需求基线）、[API 契约](design/API_CONTRACT.md)（阶段 3/4 兼容接口）和[测试报告](../测试报告.md)。

| 接入点 | 路径 | 责任 |
|---|---|---|
| 领域对象、纯规则与用例 | `src/smart_system/app/domain/` | 确认需求编号，定义端口，编排用例并调用纯规则。 |
| 数据访问 | `src/smart_system/app/storage/` | 在现有 `app` 命名空间追加迁移，仓储在调用者事务中运行。 |
| 模块装配 | `src/smart_system/app/service/container.py` | 组装仓储、时钟和外部适配器。 |
| HTTP 接口 | `src/smart_system/app/api/` | 使用 `/api`、共享会话与统一错误结构，保持路由薄。 |
| 浏览器 | `frontend/src/`（构建到 `src/smart_system/app/web/spa/`） | 当前主界面为 React SPA；`app/web/views/*.js` 为阶段 4 历史页面脚本，仅作兼容保留。 |
| 验证 | `tests/`、`scripts/verify_release.py` | 数据库和凭据使用临时目录，提交前运行测试。 |

## 后续工作衔接

> 2026-12-17 阶段 4 更新：以下 4 项已按本清单交付，入口与证据见每项末尾；实现细节与冻结参数见 [ADR-002](design/adr/ADR-002-course-content-and-qa.md)、[SRS](requirements/SRS.md) 与 [API 契约](design/API_CONTRACT.md)。

1. **账号和课程管理** ✅。先冻结账号来源、课程名册和教师授课关系的接入方式。将写用例放在领域引擎，账号与角色档案在一个事务写入。测试两类成员关系、重复导入和越权拒绝。当前实例的课程数据可由 `scripts/seed_demo.py` 安装。
   - 交付：`app/domain/engine/management.py`、`tests/test_management_api.py`；名册批量导入 `POST /api/courses/{id}/roster`（重复跳过、非法整批拒绝）；`seed_demo.py` 同时安装 3 个演示账号、3 条成员关系与 3 份示例资料。
2. **课程资料** ✅。先确认文件授权、类型、大小、留存与状态流转。写入资料前复用角色和课程成员规则，迁移 `documents` 与相关表，统一通过内核写审计。
   - 交付：`app/domain/engine/documents.py`、`app/storage/migrations.py` 的 `app` v2（`documents`/`chunks`/`qa_records`/`qa_citations`）、`tests/test_documents_api.py`；类型 md/txt、标题 1~120 字、正文 1~100000 字、默认留存 180 天、状态机 ST-02。
3. **检索和问答** ✅。在已校验的课程范围内对接资料索引及模型端口。实现前先确认可引用资料状态、结果上限、拒答阈值与测试语料。课程访问的正反例见 `tests/test_courses_api.py`。
   - 交付：`app/domain/engine/qa.py`、`tests/test_qa_api.py`；只检索 `published` 切片、top_k 默认 5/上限 20、覆盖率阈值 0.34、引用最多 3 条；本地确定性检索与抽取式作答（外部模型/索引入口预留），测试语料见测试与 `seed_demo.py`。
4. **前端和验证** ✅。从课程页接入资料及问答视图，复用 Cookie 会话与 CSRF。添加用例后同步更新 SRS、API 契约和测试计划。共享迁移、角色键和响应结构的变更由成员先协调再合并。
   - 交付：`app/web/views/documents.js`、`app/web/views/qa.js`、`tests/frontend_content.test.cjs`；`index.html` 加入导航与视图脚本，`boot.js` 使用 `core.start/refresh` 渲染视图（未改既有接口与 CSRF 机制）。SRS/API 契约/SDD/测试计划/测试报告/CHANGELOG/ADR-002 已同步。
   - 共享面仅做装配性修改：`app/api/app.py`（追加路由）、`app/service/container.py`（仓储/引擎装配）、`app/storage/migrations.py`（追加 v2）、`app/domain/rules.py`（追加规则）、`views/courses.js`（追加 `navLabel`）；既有阶段 3 的接口路径、字段、响应结构、迁移 v1 均未改动。

以 [`BR-11`](requirements/SRS.md#决策表与生命周期) 的可见性矩阵为课程访问基线。账户缺少角色档案时，课程服务拒绝访问；认证会话有效仅表示身份已验证。新基线使用 `/api` 和 Cookie 会话，旧客户端需要按现行契约适配。 [历史需求、原型和旧接口](https://github.com/gagachen51/smart_system/tree/b35699f58959a2e9e9a7b72ab5b087f1095f738d)
