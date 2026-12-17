# API 契约

> 版本：v0.1　基线日期：YYYY-MM-DD　状态：草案 / 已冻结

## 1. 总则

- 基础路径：`/api`
- 数据格式：JSON；导出接口返回 `text/csv`
- 时间格式：本地朴素时间，接口统一为 `YYYY-MM-DD HH:MM:SS`，日期为 `YYYY-MM-DD`
- 字符集：UTF-8
- 认证方式：HttpOnly 会话 Cookie + 双提交 CSRF

## 2. 统一响应契约

### 2.1 成功响应

```json
{"ok": true, "data": {}, "message": "OK"}
```

分页响应：

```json
{"ok": true, "data": {"items": [], "total": 0, "page": 1, "page_size": 20}}
```

### 2.2 失败响应

```json
{
  "ok": false,
  "error": {
    "code": "ERROR_CODE",
    "message": "面向用户的说明",
    "rule": "BR-01",
    "details": {}
  }
}
```

### 2.3 失败通道与状态码

| 通道 | 产生方式 | 事务 | 默认状态码 | 使用场景 |
|---|---|---|---|---|
| `AppError` | 抛出异常 | 回滚 | 由子类决定 | 参数、权限、不存在等纯拒绝 |
| `Result.failure` | 正常返回 | 提交 | 409 | 需保留副作用的结构化业务拒绝 |

状态码约定：

| 状态码 | 含义 |
|---|---|
| 200 / 201 | 成功 / 已创建 |
| 400 | 规则违反 |
| 401 | 未登录或会话失效 |
| 403 | 无权限、CSRF 失败、强制改密门禁 |
| 404 | 对象不存在 |
| 409 | 业务冲突或状态拒绝 |
| 422 | 请求形状校验失败 |
| 429 | 频率限制 |
| 500 / 503 | 内部错误 / 存储不可用 |

## 3. 认证与安全

### 3.1 认证接口

| 方法 | 路径 | 说明 | 是否需要 CSRF |
|---|---|---|---|
| POST | `/api/auth/login` | 登录并设置会话与 CSRF Cookie | 否 |
| POST | `/api/auth/logout` | 退出并清理 Cookie | 是 |
| GET | `/api/auth/me` | 当前账号与 CSRF 令牌 | 否 |
| POST | `/api/auth/change-password` | 修改密码并使旧会话失效 | 是 |

### 3.2 CSRF

- 非 GET 的 `/api/` 请求必须带 `X-CSRF-Token` 请求头；
- 请求头值必须与 `app_csrf` Cookie 一致（常量时间比较）；
- 失败返回 403 `CSRF_FAILED`；
- 登录接口豁免。

### 3.3 强制改密门禁

账号 `must_change_password=true` 时，仅允许访问：

- `/api/auth/me`
- `/api/auth/change-password`
- `/api/auth/logout`

其他业务接口返回 403 `PASSWORD_CHANGE_REQUIRED`。

## 4. 接口清单

| 方法 | 路径 | 权限 | 请求 | 响应 | 规则 |
|---|---|---|---|---|---|
| GET | `/api/meta` | 已登录 |  | 元数据 |  |
| GET | `/api/items` | 已登录 | `status`、`page`、`page_size` | 分页 |  |
| GET | `/api/items/{id}` | 已登录 |  | 单对象 |  |
| POST | `/api/admin/items` | 管理员 | `title`、`note` | 201 | BR-01、PR-02 |
| POST | `/api/admin/items/{id}/transition` | 管理员 | `target` | 200 / 409 | PR-03 |
| GET | `/api/admin/items.csv` | 管理员 |  | CSV | PR-04 |

新项目按实际模块替换此表，并同步更新 SRS 追踪矩阵。

## 5. 分页与排序

- `page` 从 1 开始，`page_size` 受应用参数上限约束；
- 响应必须包含 `items`、`total`、`page`、`page_size`；
- 约定稳定排序键，避免翻页重复或遗漏。

## 6. 导出契约

- 返回 UTF-8 BOM 的 CSV；
- 文本单元格经过公式注入防护，开头为 `=`、`+`、`-`、`@` 或空白后接公式前缀时加单引号；
- 超过行数上限返回 `EXPORT_LIMIT_EXCEEDED`，不静默截断；
- 导出成功与拒绝都应写入审计（按项目规则）。

## 7. 幂等与并发

- 写操作明确是否幂等；非幂等接口应使用唯一约束或请求标识防止重复；
- 唯一约束冲突在仓储层转译为业务冲突错误；
- 并发失败返回稳定错误码，不返回数据库原始错误。

## 8. 版本与兼容

- 破坏性变更必须提升版本并保留迁移说明；
- 字段新增应兼容旧客户端；
- 错误码与规则编号一旦发布不随意改名。
