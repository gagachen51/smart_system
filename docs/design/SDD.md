# 系统架构设计

> 版本 0.1 · 阶段 2 设计基线 · 2026-12-17

```mermaid
flowchart LR
    Web[浏览器经典脚本] --> API[FastAPI 路由]
    API --> Auth[内核认证]
    API --> Engine[课程用例]
    Engine --> Rules[可见性规则]
    Engine --> Repo[SQLite 仓储]
    Auth --> DB[(SQLite)]
    Repo --> DB
```

## 系统边界

`src/smart_system/core` 提供框架无关的数据库、认证、审计、配置及运行时。Web 依赖留在 `core/http`、`core/auth/routes.py` 和应用接口层。`app/domain` 定义课程对象、权限判定和仓储端口，`app/storage` 实现 SQLite 适配，`app/service` 组装运行时，`app/api` 渲染 HTTP 响应。`app/web` 以经典脚本注册视图，使用共享 `SEApp` 进行请求。

## 数据模型与规则落点

| 组件 | 表 | 要点 |
|---|---|---|
| core v1 | `core_accounts`、`core_sessions`、`audit_logs`、`system_params` | 共用内核迁移。 |
| app v1 | `account_profiles` | `account_id` 引用 `core_accounts`，角色约束为 `student`、`teacher`、`admin`。 |
| app v1 | `courses` | 整数主键，课程代码唯一，`visibility` 限定为 `enrolled` 或 `public`。 |
| app v1 | `course_members` | 课程、账户与关系类型构成复合键，外键参照课程和账户，按账户索引。 |

仓储读取课程和调用者的原始成员关系。引擎在同一读事务取出角色档案、课程和成员关系，并调用 `app/domain/rules.py` 的纯规则过滤。查询按课程代码排序，整个结果使用同一事务快照。仓储不管理提交和角色授权。初始管理员创建与业务档案写入处于同一事务，领域与装配共享内核注入时钟。未来写用例遵循 `AppError` 回滚和 `Result.failure` 可提交审计的两种语义。

## 接口、故障和部署

- API 同源部署；认证复用 HttpOnly 会话 Cookie、CSRF 和首登改密机制。认证失败、访问受限和输入错误使用内核的统一错误信封。
- SQLite 使用 WAL、锁等待及 `BEGIN IMMEDIATE` 写事务。迁移按 `(component, version)` 记录，后续只追加版本。
- 本阶段运行单进程，无后台作业或业务报表。生产认证、资料入库、检索和问答在接口冻结后接入应用端口。
- [接口契约](API_CONTRACT.md)、[测试计划](../verification/TEST_PLAN.md)和 [ADR-001](adr/ADR-001-stage3-foundation.md)提供具体约束。部署命令见[技术文档](../DEPLOY_AND_OPS.md)。
