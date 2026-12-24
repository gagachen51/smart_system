# API 契约（阶段 3 + 阶段 4）

> 历史基线说明：本文记录阶段 3/4 的兼容接口（当前仍由 `/api` 提供）。当前版本（app v10）的完整接口分组与新增接口（模型服务、Agent、会话、对话附件、课表、校历作息、教师开课、缺口、自测、运维后台等，共 64 条路径 / 83 个操作）见根目录《系统架构设计报告》第 6 节、[Agent 工作区与 RAG 架构](AGENT_RAG_ARCHITECTURE.md) 第 7 节或运行时 `/openapi.json`。

浏览器和 API 共用服务地址（同源）。开发环境 OpenAPI 由 `/openapi.json` 动态提供。所有写请求需要会话 Cookie 与 `X-CSRF-Token`。成功统一返回 `{"ok":true,"data":...,"message":"..."}`，失败统一返回 `{"ok":false,"error":{"code","message","rule","details"}}`。

## 认证与课程（阶段 3，未改动）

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

空列表为 `200` 且 `data.courses` 为 `[]`。

## 账号与课程管理（阶段 4）

| 方法与路径 | 请求 | 成功数据 | 条件 |
|---|---|---|---|
| `GET /api/accounts` | 会话 Cookie | `accounts` 数组（`account_id`、`role`、`display_name`、`status`、`must_change_password`、`created_at`） | 仅管理员（PR-04）。 |
| `POST /api/accounts` | `account`、`role`、`display_name`；可选 `password`（≥8 位）、`must_change_password` | `account_id`、`role`、`display_name`、`must_change_password`、`generated_password`、`initial_password` | 201；未给 `password` 时生成随机初始密码并强制改密；重复账号 409；弱密码 422 `WEAK_PASSWORD`。 |
| `POST /api/courses` | `code`、`name`、`term`、`visibility` | 课程对象 | 201；仅管理员；课程代码重复 409 `BR-17`。 |
| `PUT /api/courses/{course_id}` | 任一 `name`、`term`、`visibility` | 课程对象 | 仅管理员；未知字段 422。 |
| `GET /api/courses/{course_id}/members` | 会话 Cookie | `members` 数组（`account_id`、`relation`、`display_name`、`role`、`status`） | 管理员或本课程授课教师（PR-05）。 |
| `POST /api/courses/{course_id}/members` | `account_id`、`relation`（`student`/`teacher`） | `course_id`、`account_id`、`relation`、`display_name` | 201；关系必须与账号角色一致（BR-12）、重复 409；无此账号 404。 |
| `DELETE /api/courses/{course_id}/members?account_id=&relation=` | 查询参数 | `course_id`、`account_id`、`relation`、`removed` | 不存在 404。 |
| `POST /api/courses/{course_id}/roster` | `members: [{account_id, relation}]`（1~200 条） | `course_id`、`added`、`skipped`、`total` | 原子校验：任一条非法整批 422 `ROSTER_INVALID`（`details.errors`）；已存在的关系跳过（幂等）。 |

## 课程资料（阶段 4）

| 方法与路径 | 请求 | 成功数据 | 条件 |
|---|---|---|---|
| `GET /api/courses/{course_id}/documents` | 会话 Cookie | `documents` 数组、`can_manage` | 可访问课程（BR-11）；非管理员只返回 `published`。 |
| `POST /api/courses/{course_id}/documents` | `title`、`doc_type`（`md`/`txt`）、`content` | 资料对象 + `chunk_count` | 201；管理员或本课程授课教师（PR-04/PR-05）；校验 BR-14；切分为空时状态 `process_failed`。 |
| `GET /api/documents/{document_id}` | 会话 Cookie | 资料对象 + `content`、`chunk_count`、`can_manage` | 未发布资料对非管理员返回 404（BR-13）。 |
| `POST /api/documents/{document_id}/retry` | 空请求体 | 资料对象 + `chunk_count` | 仅 `process_failed` 可重试；仍无法切分返回 422 `PROCESS_FAILED`（`BR-14`）；其他状态 409 `ST-02`。 |
| `POST /api/documents/{document_id}/review` | `decision`（`approve`/`reject`）、`reason` | 资料对象 | 仅 `pending_review`；驳回必填 `reason`（BR-18）；其他状态 409 `ST-02`。 |
| `POST /api/documents/{document_id}/offline` | `reason`（1~200 字） | 资料对象 | 仅 `published` 可下架；原因缺失 422 `BR-18`；其他状态 409 `ST-02`。 |
| `POST /api/documents/purge` | 空请求体 | `deleted`、`document_ids` | 仅管理员（PR-04）；删除 `retention_until` 已到期的资料及其切片/引用。 |

## 检索与问答（阶段 4）

| 方法与路径 | 请求 | 成功数据 | 条件 |
|---|---|---|---|
| `GET /api/courses/{course_id}/search?q=&top_k=` | `q`（1~200 字符）、`top_k`（1~20，默认 5） | `course_id`、`query`、`top_k`、`hits:[{chunk_id,document_id,document_title,snippet,score}]` | 可访问课程（BR-11）；只检索已发布切片（BR-16）；按 `score` 降序、`chunk_id` 升序。 |
| `POST /api/courses/{course_id}/qa` | `question`（1~500 字符） | `id`、`course_id`、`question`、`answer`、`refused`、`score`、`citations`、`created_at` | 覆盖率低于 0.34 时 `refused=true` 且 `citations=[]`（BR-15）；否则抽取式作答并附最多 3 条引用；写 `qa_records`/`qa_citations` 与审计。 |
| `GET /api/courses/{course_id}/qa/history?limit=` | `limit`（1~50，默认 20） | `records` 数组（含 `citations`） | 只返回调用者本人的问答记录，按记录 `id` 倒序。 |

资料状态取值：`uploaded`、`processing`、`pending_review`、`published`、`rejected`、`process_failed`、`offline`（状态机 ST-02，见 SRS）。

## 错误码

| HTTP | 代码 | 场景 |
|---|---|---|
| 401 | `UNAUTHENTICATED` | 会话缺失、过期或已注销。 |
| 403 | `PASSWORD_CHANGE_REQUIRED` | 首次改密未完成。 |
| 403 | `FORBIDDEN` | 无业务角色（`PR-03`）、课程不可见（`BR-11`）、非管理员（`PR-04`）、非本课程教师（`PR-05`）。 |
| 403 | `CSRF_FAILED` | 写请求的 CSRF 校验失败。 |
| 404 | `NOT_FOUND` | 课程/资料/成员关系/账号不存在，或未发布资料对非管理员不可见（`BR-13`）。 |
| 409 | `CONFLICT` | 账号/课程代码/成员关系重复，或资料状态跃迁非法（`ST-02`，`rule=ST-02`；课程代码重复 `rule=BR-17`；重复关系 `rule=BR-12`）。 |
| 422 | `VALIDATION_ERROR` | 请求字段校验失败。 |
| 422 | `VALIDATION_ERROR`（`code=WEAK_PASSWORD` / `ROSTER_INVALID` / `BR-14` / `BR-18` / `BR-12`） | 规则校验失败，`rule` 字段给出对应规则编号。 |
| 422 | `PROCESS_FAILED` | 资料重试后仍无法切分（`rule=BR-14`）。 |
| 503 | `STORAGE_UNAVAILABLE` | SQLite 操作暂时不可用。 |
