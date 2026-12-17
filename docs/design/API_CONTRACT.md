# 阶段 3 API 契约

浏览器和 API 共用服务地址。开发环境 OpenAPI 由 `/openapi.json` 动态提供。

| 方法与路径 | 请求 | 成功数据 | 条件 |
|---|---|---|---|
| `POST /api/auth/login` | `account`、`password` | `user`、`csrf_token`、`expires_in` | 设置会话和 CSRF Cookie。 |
| `GET /api/auth/me` | 会话 Cookie | `user`、`csrf_token`、`expires_at` | 允许强制改密状态。 |
| `POST /api/auth/change-password` | `old_password`、`new_password` | `null` | 会话及 `X-CSRF-Token`，改密后登录状态失效。 |
| `POST /api/auth/logout` | 会话 Cookie 及 `X-CSRF-Token` | `null` | 清除会话。 |
| `GET /api/courses` | 会话 Cookie | `courses` 数组 | 只返回调用者可见的课程，按 `code` 升序。 |

```json
{"ok":true,"data":{"courses":[{"id":1,"code":"SE101","name":"软件工程","term":"2026 秋","visibility":"public"}]},"message":"OK"}
```

空列表为 `200` 且 `data.courses` 为 `[]`。失败统一返回 `ok: false` 和 `error` 对象，字段包含 `code`、`message`、`rule`、`details`。

| HTTP | 代码 | 场景 |
|---|---|---|
| 401 | `UNAUTHENTICATED` | 会话缺失、过期或已注销。 |
| 403 | `PASSWORD_CHANGE_REQUIRED` | 首次改密未完成。 |
| 403 | `FORBIDDEN` | 课程接口无法获取有效的业务角色档案，规则 `PR-03`。 |
| 403 | `CSRF_FAILED` | 写请求的 CSRF 校验失败。 |
| 422 | `VALIDATION_ERROR` | 请求校验失败。 |
| 503 | `STORAGE_UNAVAILABLE` | SQLite 操作暂时不可用。 |
