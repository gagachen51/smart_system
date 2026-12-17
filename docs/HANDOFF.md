# 后续成员对接文档

## 接手入口

从 `main` 建功能分支。按 [README](../README.md) 启动本地服务，再用演示数据验证课程页和管理员首登改密。查阅 [SRS](requirements/SRS.md) 的已定业务规则、[API 契约](design/API_CONTRACT.md)和[测试报告](verification/TEST_REPORT.md)。

| 接入点 | 路径 | 责任 |
|---|---|---|
| 领域对象、纯规则与用例 | `src/smart_system/app/domain/` | 确认需求编号，定义端口，编排用例并调用纯规则。 |
| 数据访问 | `src/smart_system/app/storage/` | 在现有 `app` 命名空间追加迁移，仓储在调用者事务中运行。 |
| 模块装配 | `src/smart_system/app/service/container.py` | 组装仓储、时钟和外部适配器。 |
| HTTP 接口 | `src/smart_system/app/api/` | 使用 `/api`、共享会话与统一错误结构，保持路由薄。 |
| 浏览器 | `src/smart_system/app/web/` | 用 `SEApp.core.api()` 发请求，以 `registerView()` 注册经典脚本视图。 |
| 验证 | `tests/`、`scripts/verify_release.py` | 数据库和凭据使用临时目录，提交前运行测试。 |

## 后续工作衔接

1. **账号和课程管理**。先冻结账号来源、课程名册和教师授课关系的接入方式。将写用例放在领域引擎，账号与角色档案在一个事务写入。测试两类成员关系、重复导入和越权拒绝。当前实例的课程数据可由 `scripts/seed_demo.py` 安装。
2. **课程资料**。先确认文件授权、类型、大小、留存与状态流转。写入资料前复用角色和课程成员规则，迁移 `documents` 与相关表，统一通过内核写审计。
3. **检索和问答**。在已校验的课程范围内对接资料索引及模型端口。实现前先确认可引用资料状态、结果上限、拒答阈值与测试语料。课程访问的正反例见 `tests/test_courses_api.py`。
4. **前端和验证**。从课程页接入资料及问答视图，复用 Cookie 会话与 CSRF。添加用例后同步更新 SRS、API 契约和测试计划。共享迁移、角色键和响应结构的变更由成员先协调再合并。

以 [`BR-11`](requirements/SRS.md#决策表与生命周期) 的可见性矩阵为课程访问基线。账户缺少角色档案时，课程服务拒绝访问；认证会话有效仅表示身份已验证。新基线使用 `/api` 和 Cookie 会话，旧客户端需要按现行契约适配。 [历史需求、原型和旧接口](https://github.com/gagachen51/smart_system/tree/b35699f58959a2e9e9a7b72ab5b087f1095f738d)
