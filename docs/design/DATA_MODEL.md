# 数据存储与 13 张表

> 对应代码：`src/smart_system/core/db/core_migrations.py`（core v1）、`src/smart_system/app/storage/migrations.py`（app v1 + app v2）、`src/smart_system/app/storage/content_repository.py`（阶段 4 读写）。
> 实现以代码与实测为准；SQLite 系统表（`sqlite_*`）不计入 13 张。

## 1. 数据存在哪里

| 内容 | 位置 | 是否提交 git |
|---|---|---|
| 主数据库（SQLite，WAL 模式） | `<项目根>/var/app.db`；运行时同目录自动出现 `app.db-wal`、`app.db-shm` | 否（`.gitignore` 忽略 `var/`、`*.db*`） |
| 初始管理员一次性凭据 | `<项目根>/initial_admin_credentials.txt` | 否（`.gitignore`） |
| 备份文件 | `python scripts/backup.py --out backup` 输出到 `<项目根>/backup/` | 否 |
| `.env`（可选配置） | `<项目根>/.env` | 否（只保留 `.env.example`） |
| 代码、脚本、文档 | `src/`、`scripts/`、`docs/`、`tests/` | 是 |
| 运行日志 | 仅输出到控制台，不写日志文件 | — |
| 浏览器 Cookie | `app_session`（HttpOnly）与 `app_csrf`（可读，用于 CSRF 头） | — |

- 路径解析：相对路径按项目根（`BaseSettings.project_root`）解析；默认 `SMART_SYSTEM_DB_PATH=var/app.db`。
- 每个运行副本有自己的库：在 `C:\Users\10\smart_system` 里运行就是那个副本的 `var/app.db`，当前演示服务用的是 `smart_system_v2/var/app.db`。
- 测试库隔离：`tests/conftest.py` 的 `settings` 夹具使用 pytest 临时目录（`tmp_path/test.db`）；`scripts/verify_release.py` 使用独立临时目录并校验开发库未被改动（`DEV_DB_UNTOUCHED=true`）。
- 数据库连接参数（`core/db/database.py`）：`PRAGMA foreign_keys=ON`、`busy_timeout=5000`、`synchronous=NORMAL`、`temp_store=MEMORY`，库文件启用 `journal_mode=WAL`，写事务用 `BEGIN IMMEDIATE`。

## 2. 表总览（13 张）

| 组件 / 迁移 | 表 | 用途 |
|---|---|---|
| core v1（内核） | `core_accounts` | 账号与密码哈希、账号状态、强制改密标记 |
| core v1 | `core_sessions` | 登录会话（Cookie 令牌哈希、CSRF 令牌、过期时间） |
| core v1 | `audit_logs` | 追加式审计日志（触发器禁止 UPDATE/DELETE） |
| core v1 | `system_params` | 系统参数键值 |
| core v1 | `app_secrets` | 应用级密钥键值 |
| 内核迁移管理 | `schema_migrations` | 已应用迁移（component, version, name, applied_at） |
| app v1 | `account_profiles` | 账号业务角色档案（student / teacher / admin） |
| app v1 | `courses` | 课程（代码唯一、可见范围；app v3 增加上课时间 `schedule`） |
| app v1 | `course_members` | 课程名册（student 选课 / teacher 授课） |
| app v2 | `documents` | 课程资料（类型、状态机、正文、留存） |
| app v2 | `chunks` | 资料切片（检索单位） |
| app v2 | `qa_records` | 问答记录（含拒答） |
| app v2 | `qa_citations` | 回答的引用快照 |

## 3. 逐表说明

### 3.1 内核表（core v1）

**`core_accounts`**（账号）

| 字段 | 说明 |
|---|---|
| `id` TEXT PK | 账号标识（写入前做 NFKC、去空白、转小写归一化） |
| `password_hash` TEXT | PBKDF2-SHA256 摘要，格式 `pbkdf2_sha256$迭代次数$盐$摘要`；不存明文 |
| `status` TEXT | `active` / `disabled`，默认 `active` |
| `must_change_password` INTEGER | 0/1；首次管理员与管理员创建的账号默认 1，改密后置 0 |
| `created_at` / `updated_at` TEXT | 本地时间文本（`YYYY-MM-DD HH:MM:SS`） |

**`core_sessions`**（会话）

| 字段 | 说明 |
|---|---|
| `token_hash` TEXT PK | 会话令牌的 SHA-256；明文令牌只存在于浏览器 HttpOnly Cookie |
| `account_id` TEXT FK → `core_accounts(id)` ON DELETE CASCADE | 所属账号 |
| `created_at` / `expires_at` / `last_seen_at` TEXT | 创建/过期/最近活动时间（默认空闲 30 分钟、绝对 8 小时，可配置） |
| `ip` / `user_agent` TEXT | 登录来源（审计与排查用） |
| `csrf_token` TEXT | CSRF 令牌（双提交：与 `app_csrf` Cookie 和 `X-CSRF-Token` 头比对） |

索引：`ix_core_sessions_account(account_id)`、`ix_core_sessions_expiry(expires_at)`。登录写入、注销删除、过期由认证流程拒绝并可由 `purge_expired` 清理。

**`audit_logs`**（审计，追加写）

| 字段 | 说明 |
|---|---|
| `id` TEXT PK | 事件 ID（`A-<16 位 hex>`） |
| `actor_id` / `actor_role` TEXT | 操作者账号与角色 |
| `action` TEXT | 动作名，如 `account.create`、`course.create`、`member.add`、`roster.import`、`document.upload`、`document.review`、`document.offline`、`document.purge`、`qa.ask` 等 |
| `target_type` / `target_id` TEXT | 目标对象类型与标识（account / course / document / qa_record） |
| `result` TEXT | 默认 `success`；失败场景可记 `failed` 等 |
| `details_json` / `before_json` / `after_json` TEXT | 结构化详情、变更前后；敏感键（password、token、secret、credential、csrf、authorization、cookie）自动替换为 `[REDACTED]` |
| `ip` / `created_at` TEXT | 来源 IP、时间 |

索引：`ix_audit_logs_time(created_at)`、`ix_audit_logs_actor(actor_id)`。
**只追加**：触发器 `trg_audit_logs_no_update`、`trg_audit_logs_no_delete` 禁止 UPDATE/DELETE。

**`system_params`**（系统参数）与 **`app_secrets`**（应用密钥）

- `system_params(code PK, value, updated_at, updated_by)`、`app_secrets(key PK, value, updated_at)` 是内核预留的通用键值表；当前阶段未写入业务数据（演示库为空）。业务阈值（如检索阈值）目前以 `app/domain/rules.py` 常量冻结，见 SRS/ADR-002。

### 3.2 迁移管理表

**`schema_migrations`**：`component`、`version`、`name`、`applied_at`，主键 `(component, version)`。迁移按组件独立编号、只追加版本；当前应用记录为 `("core", 1)`、`("app", 1)`、`("app", 2)`、`("app", 3)`，重复 `init-db` 返回 `APPLIED=[]`。

### 3.3 应用表（app v1）

**`account_profiles`**（角色档案，与账号 1:1）

`account_id` TEXT PK FK → `core_accounts(id)` ON DELETE CASCADE；`role` TEXT CHECK ∈ {student, teacher, admin}；`display_name` TEXT；`created_at` / `updated_at`。管理员创建账号时与 `core_accounts` 同事务写入；初始化管理员自动写入 `admin / 系统管理员`。

**`courses`**（课程）

`id` INTEGER PK；`code` TEXT UNIQUE 且去空白非空；`name`、`term` 非空；`visibility` CHECK ∈ {enrolled, public} 默认 `enrolled`；`schedule` TEXT 默认 `''`（上课时间，0~80 字符，app v3 增加，可选）。课程代码重复由唯一约束拒绝（规则 BR-17，接口 409）。

**`course_members`**（名册）

`course_id` FK → `courses(id)` ON DELETE CASCADE；`account_id` FK → `core_accounts(id)` ON DELETE CASCADE；`relation` CHECK ∈ {student, teacher}；复合主键 `(course_id, account_id, relation)`；索引 `ix_course_members_account(account_id, relation, course_id)`。批量导入用 `INSERT OR IGNORE`（重复跳过、幂等），关系类型必须与账号角色一致（规则 BR-12）。

### 3.4 应用表（app v2，阶段 4 新增）

**`documents`**（课程资料）

| 字段 | 说明 |
|---|---|
| `id` INTEGER PK | 资料 ID |
| `course_id` INTEGER FK → `courses(id)` ON DELETE CASCADE | 所属课程 |
| `title` TEXT，`CHECK (length(trim(title)) > 0)` | 标题（1~120 字，规则 BR-14） |
| `doc_type` TEXT CHECK ∈ {md, txt} | 类型 |
| `status` TEXT CHECK ∈ {uploaded, processing, pending_review, published, rejected, process_failed, offline} | 状态机 ST-02 |
| `content` TEXT | 正文（当前为文本，长度 1~100000 字） |
| `char_count` INTEGER ≥ 0 | 正文字数 |
| `uploader_id` TEXT FK → `core_accounts(id)` ON DELETE RESTRICT | 上传者（有资料时账号不可删除） |
| `reason` TEXT 默认 `''` | 驳回/下架原因（规则 BR-18） |
| `retention_until` TEXT | 留存到期时间 = 创建时间 + 180 天 |
| `created_at` / `updated_at` / `published_at` TEXT | 创建、更新、发布时间（`published_at` 可空） |

索引：`ix_documents_course(course_id, status, id)`。

**`chunks`**（切片）

`id` INTEGER PK；`document_id` INTEGER FK → `documents(id)` ON DELETE CASCADE；`seq` INTEGER ≥ 0；`text` TEXT；`char_count` INTEGER ≥ 0；`UNIQUE(document_id, seq)`；索引 `ix_chunks_document(document_id, seq)`。切分规则：按空行分段、每段 ≤600 字，段内超长继续按 600 字切分；只检索 `status='published'` 资料下的切片（规则 BR-16）。

**`qa_records`**（问答记录）

`id` INTEGER PK；`course_id` FK → `courses(id)` ON DELETE CASCADE；`account_id` FK → `core_accounts(id)` ON DELETE CASCADE；`question` / `answer` TEXT；`refused` INTEGER 0/1 CHECK；`score` REAL（最高相关度）；`created_at` TEXT。索引 `ix_qa_records_account(account_id, course_id, id)`。拒答也记录；历史接口只返回本人记录。

**`qa_citations`**（引用快照）

`id` INTEGER PK；`qa_id` FK → `qa_records(id)` ON DELETE CASCADE；`chunk_id` FK → `chunks(id)` ON DELETE CASCADE；`document_id` INTEGER NOT NULL；`document_title` / `snippet` TEXT；`score` REAL；`rank` INTEGER；索引 `ix_qa_citations_qa(qa_id, rank)`。只在非拒答时写入，每次最多 3 条；删除资料或切片时，对应的引用行随外键级联删除。

## 4. 关系与级联

```
core_accounts 1─1 account_profiles            (删账号 → 档案级联删)
core_accounts 1─n core_sessions               (删账号 → 会话级联删)
core_accounts 1─n course_members              (删账号 → 名册级联删)
core_accounts 1─n documents (ON DELETE RESTRICT，有资料时不允许删账号)
core_accounts 1─n qa_records                  (删账号 → 问答级联删)
courses       1─n course_members              (删课程 → 名册级联删)
courses       1─n documents                   (删课程 → 资料级联删)
courses       1─n qa_records                  (删课程 → 问答级联删)
documents     1─n chunks                      (删资料 → 切片级联删)
qa_records    1─n qa_citations                (删记录 → 引用级联删)
chunks        1─n qa_citations                (删切片 → 引用级联删)
audit_logs    独立，只追加（触发器禁止改删）
schema_migrations / system_params / app_secrets  独立
```

## 5. 迁移版本

| 迁移 | 组件 | 版本 | 名称 | 主要内容 |
|---|---|---|---|---|
| `core` | core | 1 | `core_accounts_sessions_audit_params` | `core_accounts`、`core_sessions`、`audit_logs`（含触发器）、`system_params`、`app_secrets` |
| `app` | app | 1 | `course_catalog` | `account_profiles`、`courses`、`course_members` |
| `app` | app | 2 | `course_content_and_qa` | `documents`、`chunks`、`qa_records`、`qa_citations` |
| `app` | app | 3 | `course_schedule` | `ALTER TABLE courses ADD COLUMN schedule TEXT NOT NULL DEFAULT ''`（上课时间） |

- 已应用迁移只追加，不改历史；`Database.migrate()` 在一个 `BEGIN IMMEDIATE` 事务内按顺序执行未应用项并写 `schema_migrations`；首次初始化输出 `APPLIED=[["core", 1], ["app", 1], ["app", 2], ["app", 3]]`，第二次为空。
- 阶段 4 新增 `app` v2；`app` v3（上课时间）只给 `courses` 追加一列 `schedule`，不新增表、不改既有列，也不改动 `core` v1 与 `app` v1。

## 6. 安全与隐私

- **密码**：PBKDF2-SHA256（默认 260,000 次迭代 + 随机盐），库中只有摘要；密码策略 ≥8 位且至少三类字符（小写/大写/数字/符号）。
- **会话**：Cookie 为 HttpOnly；库中只存令牌 SHA-256 与 CSRF 令牌；写请求要求 Cookie `app_csrf` 与请求头 `X-CSRF-Token` 一致，否则 403 `CSRF_FAILED`。
- **审计脱敏**：`AuditWriter` 对敏感键递归替换为 `[REDACTED]`；审计表用触发器防止篡改/删除。
- **文件安全**：`var/`、`*.db*`、`initial_admin_credentials.txt`、`.env` 在 `.gitignore` 中；生产环境要求 `SMART_SYSTEM_COOKIE_SECURE=true` 且禁止演示模式；服务只把 `core/web` 与 `app/web` 两个静态目录挂到 HTTP，不暴露数据库文件。
- **权限**：所有写接口在引擎内判定角色与归属（PR-04 管理员专属、PR-05 本课程教师、BR-11 课程可见性、BR-12 名册关系匹配角色、BR-13 未发布资料不可见）。

## 7. 数据生命周期、留存与清理

| 数据 | 产生 | 变更 / 终态 | 清理 |
|---|---|---|---|
| 资料 `documents` | 上传（`pending_review` 或 `process_failed`） | 审核通过 `published` / 驳回 `rejected`；重试回 `pending_review`；发布后可下架 `offline` | 管理员调用 `POST /api/documents/purge` 删除 `retention_until` 到期的资料（默认 180 天），级联删除 `chunks` 与 `qa_citations`，写 `document.purge` 审计 |
| 切片 `chunks` | 上传/重试时按正文切分 | 随资料状态变化不单独改 | 随资料删除级联删除；重试时先删后插 |
| 问答 `qa_records` / `qa_citations` | 每次提问（拒答也记录） | 拒答无引用；非拒答最多 3 条引用快照 | 随课程/账号/切片删除级联；无单独清理接口 |
| 会话 `core_sessions` | 登录 | `last_seen_at` 更新；注销删除 | 过期后认证失败，`purge_expired` 可清过期行 |
| 审计 `audit_logs` | 所有写操作 | 只追加 | 禁止 UPDATE/DELETE（无清理接口） |
| 课程 / 名册 / 档案 | 管理员/教师写操作 | 改名、改可见范围、增删成员 | 随账号/课程删除级联 |

说明：被驳回或下架的资料**不删除**，只是对非管理员不可见、不参与检索；需要释放空间由管理员按留存清理。

## 8. 不属于数据库的数据

- 代码、前端脚本与样式：`src/smart_system/core/web/`、`src/smart_system/app/web/`（静态文件，随代码提交）。
- 需求/设计/测试文档：`docs/`；演示脚本：`scripts/seed_demo.py`（运行后才把演示数据写进库）。
- 资料正文当前存在 `documents.content`（JSON 文本），**没有**单独的文件存储目录；二进制文件解析留待后续切片。
- 运行日志仅控制台输出；配置来自进程环境变量与可选 `.env`。

## 9. 运维速查

```powershell
cd C:\Users\10\Desktop\seat_reservations-main\smart_system_v2
$py = "C:\Users\10\Desktop\seat_reservations-main\.baseline\env\py\cpython-3.12.13-windows-x86_64-none\python.exe"

# 查看当前数据库文件、是否可写
& $py run.py doctor

# 在线备份 / 恢复（建议备份用脚本，不要直接拷运行中的 .db）
& $py scripts\backup.py --out backup
& $py scripts\backup.py --restore backup\<某备份文件>.db --to var\restore-check.db
& $py run.py --db var\restore-check.db doctor

# 重置演示数据（先停服务）：删 var\app.db* 与 initial_admin_credentials.txt 后
& $py run.py init-db
& $py run.py init-admin
$env:SMART_SYSTEM_DEMO_MODE = 'true'
& $py scripts\seed_demo.py
```

```python
# check_db.py：查看表清单与部分表行数（保存为 check_db.py 后运行：& $py check_db.py）
import sqlite3

conn = sqlite3.connect("var/app.db")
print([r[0] for r in conn.execute(
    "SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name"
)])
for table in ("core_accounts", "courses", "course_members", "documents", "chunks", "qa_records", "audit_logs"):
    print(table, conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
```

- 直接用图形工具查看：DB Browser for SQLite / Navicat 打开 `var/app.db`。
- 备份策略：停机拷贝时需同时拷 `app.db`、`app.db-wal`、`app.db-shm`；在线备份用 `scripts/backup.py`（SQLite 在线备份 API + 完整性检查）。
- 测试与自检不触碰 `var/app.db`（`verify_release.py` 会输出 `DEV_DB_UNTOUCHED=true`）。

## 10. 与文档的对应

- 需求/规则与数据字典：[SRS](../requirements/SRS.md)（对象及数据字典、决策表 PR-04/PR-05/BR-12~BR-18/ST-02）。
- 架构与数据流：[SDD](SDD.md)；阶段 4 决策：[ADR-002](adr/ADR-002-course-content-and-qa.md)。
- 接口字段：[API 契约](API_CONTRACT.md)；验证证据：[测试报告](../verification/TEST_REPORT.md) 阶段 4 节。
