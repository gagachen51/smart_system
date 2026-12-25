# 知课（smart_system）系统说明文档

> 适用版本：`app v11`（当前分支 `fix/light-hardening-and-docs`，基线提交 `ddd4dcf`）。
> 口径原则：本文所有数字、路由、表名、环境变量、阈值与状态均来自当前工作区代码、实测输出与《测试报告.md》，不照搬历史基线文档。路径统一使用 `<repo_root>` 占位。

---

## 1. 项目定位与文档口径说明

**知课（`smart_system`）** 是面向课程学习的智能问答与知识检索系统：学生与教师围绕课程资料、自定义笔记、课表与对话附件进行有出处、可拒答的问答，并延伸到自测、资料缺口反馈、AI 作业与课堂讲稿；管理员在独立运维后台负责账号处置、知识库巡检与平台默认检索模型配置。

**适用读者**：团队答辩成员、接手开发的同学、需要核对实现边界的测试与运维人员。

### 文档索引与权威度

| 文档 | 定位与权威度 |
|---|---|
| [系统说明文档](SYSTEM_GUIDE.md)（本文） | **现行口径**：架构、模块、数据、接口、安全、测试与已知限制，以 `app v11` 代码为准 |
| [操作与运维手册](USER_MANUAL.md) | **现行口径**：部署启动、分角色操作、排错 FAQ，菜单与按钮名取自 `frontend/src/` |
| [系统架构设计报告](../系统架构设计报告.md) | app v11 交付设计报告；部分规模统计与本分支实测有出入，以本文实测为准 |
| [测试报告](../测试报告.md) | app v11 交付测试记录（102 项 pytest + Playwright E2E）；本分支新增回归后的数字见[阶段测试报告](verification/TEST_REPORT.md)与本文第 8 节 |
| [部署与运维](DEPLOY_AND_OPS.md) | 启动与运维参考；其中阶段 4 的旧界面名称（课程资料页/检索问答页）已过时，以[操作手册](USER_MANUAL.md)为准 |
| [文档索引](README.md) | 全量文档导航 |
| [工程工作流](WORKFLOW.md)、[ADR-001](ADR-001-baseline-alignment.md)、[ADR-002](design/adr/ADR-002-course-content-and-qa.md)、[团队并行工作流](TEAM_WORKFLOW.md)、`docs/tasks/TASK-01~04.md` | **历史基线**：Phase 0 / 阶段 4 的并行分支、经典脚本前端与本地确定性问答条款，不代表现行代码；顶部已加历史说明框 |
| [Agent 工作区与 RAG 架构](design/AGENT_RAG_ARCHITECTURE.md) | 能力说明仅覆盖到 `v10`，未含 `app v11` 的 AI 作业与讲稿，作历史参考 |
| [需求规格说明书](../需求规格说明书.md)、`A-*.md`、`B-*.md`、`attachments/`、`prototype/` | **只读历史归档**，不随开发改动 |

---

## 2. 总体架构与目录结构

系统为**单体前后端同源部署**：FastAPI 提供全部 `/api/*` 与 SSE 流式接口，同时直接托管 React 18 + TypeScript + Vite 的构建产物（`src/smart_system/app/web/spa/index.html` 与 `assets/`），无需独立前端服务器。持久化使用 SQLite（WAL 模式）与本地嵌入式 Qdrant（也可通过配置切换远程 Qdrant）。

- **单向依赖边界**：`src/smart_system/core/` 是通用内核（配置、数据库与迁移、认证会话、CSRF、备份、HTTP 装配、CLI），不含业务导入；`src/smart_system/app/` 依赖 `core/`，承载领域规则、引擎、仓储、路由与集成适配。
- **前端与静态资源**：`frontend/src/` 为 React SPA 源码；`src/smart_system/app/web/spa/` 为已提交构建产物；`src/smart_system/app/web/` 下的旧经典脚本视图为阶段 3/4 历史兼容文件，不参与现行 SPA 页面导航。

```mermaid
flowchart TB
    U[浏览器 / React 18 SPA] -->|同源 HTTP + SSE| F[FastAPI 应用装配<br/>core/http/app.py]
    F --> MW[RequestMiddleware<br/>CSRF 双提交 / 安全头 / 请求 ID]
    MW --> R[/api/* 路由层<br/>app/api/routes/*.py]
    MW --> S[/ 静态托管<br/>app/web/spa/index.html]
    R --> E[AppEngine 领域引擎层]
    E -->|读写事务| DB[(SQLite WAL<br/>var/app.db)]
    E -->|向量 upsert/query| Q[(Qdrant<br/>本地嵌入或远程)]
    E -->|HTTP 模型调用| G[ModelGateway<br/>url_guard 校验]
    G --> P[用户自配 OpenAI 兼容模型]
    G --> PP[平台默认 embedding / rerank]
    E --> L[本地解析<br/>RapidOCR / faster-whisper / pypdf...]
```

纯文本等价视图：`浏览器 → FastAPI(CSRF/会话) → 路由 → AppEngine → {SQLite WAL, Qdrant, ModelGateway(外部模型), 本地 OCR/ASR/文档解析}`。

### 目录速览

| 路径 | 职责 |
|---|---|
| `src/smart_system/core/` | 通用内核：配置、SQLite/迁移/备份、认证与会话、HTTP 中间件、CLI |
| `src/smart_system/app/api/routes/` | 14 个路由模块（含 3 个空占位），统一挂到 `/api` |
| `src/smart_system/app/domain/engine/` | 业务引擎：RAG、资料、教学、作业、讲稿、测验、课表、管理员等 |
| `src/smart_system/app/domain/rag/` | 混合检索、提示词、作业/讲稿/课表文本规则 |
| `src/smart_system/app/integrations/` | Qdrant、文件解析、OCR、PPT 导出、`url_guard` SSRF 防护 |
| `src/smart_system/app/service/` | 容器装配、模型网关、附件/课件服务、课表导入 |
| `src/smart_system/app/storage/` | 仓储与 `app v1~v11` 迁移 |
| `src/smart_system/app/web/` | `spa/` 构建产物 + 旧脚本视图（历史兼容） |
| `frontend/src/` | React SPA 源码（18 个文件） |
| `scripts/`、`run.py` | 启动、演示数据、备份、发布自检、项目生成 |
| `tests/`、`prototype/` | 后端与经典脚本测试；`prototype/` 为只读归档 |

---

## 3. 代码规模与真实基线统计

统计口径：对当前分支 `ddd4dcf` 已跟踪文件按行计数（`wc -l` 等价），代码目录按扩展名过滤；含空行与注释。

| 目录 | 文件数 | 行数 |
|---|---:|---:|
| `src/smart_system/app/*.py` | 70 | 15,291 |
| `src/smart_system/core/*.py` | 29 | 2,836 |
| `frontend/src/*` | 18 | 11,650 |
| `tests/*.py`（含 `test_light_hardening.py`） | 22 | 4,553 |
| `tests/*.cjs` | 3 | 169 |
| `scripts/*.py` | 4 | 690 |
| `scripts/*`（含启动脚本） | 6 | 834 |
| `prototype/*`（只读归档） | 9 | 3,702 |

**与《系统架构设计报告.md》的关键差异**：报告记录 app 69 文件 / 15,130 行、frontend 18 / 11,643、tests 23 / 4,542；本分支新增 `integrations/url_guard.py`、`tests/test_light_hardening.py` 并修正若干测试，实测为 app 70 / 15,291、frontend 18 / 11,650、tests 25 文件（22 `.py` + 3 `.cjs`）/ 4,722 行。

- **迁移版本**：`core v1` + `app v1~v11`（`app v3` 名称为 `parallel_module_contracts`；历史变更见第 9 节）。
- **表数量**：迁移定义 36 张 app 表 + 4 张 core 表，加 `schema_migrations` 共 **41 张业务表**；空库实测 `sqlite_master` 为 43 张（另含 SQLite 内部 `sqlite_sequence`）。
- **接口规模**：OpenAPI **76 条路径 / 95 个操作**（与《测试报告.md》第 7.1 节一致）。

---

## 4. 角色体系与权限矩阵

角色由 `account_profiles.role` 决定：`student` / `teacher` / `admin`；公开注册可选 `student` 或 `teacher`，`admin` 只由 `init-admin` 或管理员后台创建。

| 能力 | 匿名访客 | 学生 | 教师 | 管理员 |
|---|:--:|:--:|:--:|:--:|
| 登录 / 注册 / 首登改密 | 登录、注册 | 需首登改密（初始管理员） | 同左 | 同左 |
| 学习端聊天页与 Agent | 否 | 是 | 是 | **否**（直接进入独立运维后台） |
| 官方课程资料、作业、课程 Agent | 否 | **须先加入课程** | 仅本人所授课程 | 目录兜底维护（不进对话页） |
| 公开课 | 可见目录 | 无需邀请码直接加入后可见资料 | 自助开课时可选公开 | 可设公开/仅选课 |
| 凭邀请码加课 | 否 | 是 | 是 | 是 |
| 自定义课程 / 个人资料 / 课表 | 否 | 是（仅本人可见） | 是 | 运维视角查看统计 |
| 教师工作台（开课、课件、缺口处理） | 否 | 否 | 是 | 否 |
| 运维后台（账号、知识库、模型、系统、审计） | 否 | 否 | 否 | 是 |
| 匿名自助注册教师 | — | — | **当前允许**（见第 9 节，无邀请码校验） | — |

补充边界：账号状态停用后无法登录；初始管理员及后台重置密码的账号均设 `must_change_password=1`，首次登录必须改密；所有写操作（除 `/api/auth/login`、`/api/auth/register`）均要求 CSRF 双提交校验。

---

## 5. 核心业务模块与主链路

### 5.1 认证、会话、CSRF 与管理员初始化
- 注册 `POST /api/auth/register`：账号 3–32 位字母/数字/`_ . -` 且以字母或数字开头；密码至少 8 位并含大写、小写、数字、符号中的三类（`core/security.py:13`）。
- 登录 `POST /api/auth/login` 下发 `HttpOnly` 会话 Cookie 与可读 CSRF Cookie；前端在 `X-CSRF-Token` 中回传（`frontend/src/api.ts:30`）。`core/http/app.py:29` 仅豁免登录与注册；其余写请求缺 token 返回 `403 CSRF_FAILED`。
- `init-admin` 由 `core/auth/service.py:446` 按 `account_profiles.role='admin'` 计数判断是否已有管理员；已有管理员时打印 `INITIAL_ADMIN_CREATED=false` 与跳过原因，新建时输出一次性凭据文件路径 `CREDENTIALS_FILE=`。

### 5.2 课程 Agent（工作区）与多源知识库
界面称「Agent」，数据库为 `workspaces`。学生可自由新建/组合多个官方课程、自定义课程和个人资料（`workspace_notes`），并可开关「我的课表」查询；教师端**每门所授课程自动对应一个独立 Agent**（一门课一个，不跨课程组合）。知识来源包括：官方课已发布资料、自定义课程切片、个人资料、课表课、对话附件。

### 5.3 混合 RAG 链路
以 `app/domain/engine/rag.py` 与 `app/domain/rag/hybrid.py` 为准：

```mermaid
flowchart LR
    Q[用户提问 / 课程资料候选] --> C[SQLite 候选白名单<br/>已发布资料 + 笔记 + 自定义 + 本会话附件]
    C --> V[Qdrant 向量检索<br/>collection_name(p{id}:{model}, dim)]
    C --> B[BM25 + 词面重合]
    V --> H[加权融合 + RRF 排序<br/>vector 0.6 / bm25 0.4, rrf_k=60]
    B --> H
    H --> G{证据门控<br/>threshold=0.16}
    G -->|最佳分 < 0.16| R[拒答 refused<br/>资料不足 + 反馈入口]
    G -->|通过| RR[可选重排 rerank]
    RR --> A[生成回答 + [1][2] 引用卡片]
```

- 实际相似度阈值为 **`0.16`**（`rag.py:1804,1916`），低于该值返回拒答（`reason=insufficient_evidence`，文案见 `domain/rag/prompt.py:18`）；门控后的候选还需 ≥ `0.16 * 0.65` 才进入 `top_k`。
- 融合权重为向量 0.6、BM25 0.4（BM25 归一部分 0.55 + 词面重合 0.45），RRF `k=60`；可选重排由 `SMART_SYSTEM_RERANK_ENABLED` 控制。
- 引用来源卡片标签：`课程`/`我的课程`/`我的资料`/`对话附件`（`App.tsx:1605-1609`）；回答通过 `POST /api/conversations/{id}/messages/stream` 以 SSE 事件 `meta` → `delta` → `done` 流式返回。

### 5.4 双层模型服务架构
- **平台默认检索模型**（`platform_providers`）：运维后台配置免费向量/重排默认服务，预置硅基流动 `BAAI/bge-m3` 与 `BAAI/bge-reranker-v2-m3`，Key 加密入库、仅展示掩码。
- **个人模型配置**（`model_providers`）：用户自接对话模型及可选覆盖向量/重排；`provider_runtime()` 先查个人默认，再回退平台默认（`rag.py:295-300`）。**对话模型无平台默认，必须由用户配置**。
- 用户 API Key 使用 `SMART_SYSTEM_SECRET_KEY` 加密存于 `app_secrets`，接口返回 `has_api_key` 与掩码 `api_key_hint`，不回传明文。

### 5.5 智能课表导入与校历作息问答
`TimetableImportService`（`service/timetable_import.py`）支持图片（本地 RapidOCR，配置视觉模型后增强）、Excel/CSV/TXT/MD/JSON 与粘贴文本，导入上限 10MB；解析先返回预览，可删除错误条目后 `POST /api/timetable/import` 批量入库。校历与作息（`academic_terms`、`bell_schedules`）配置第一周开始日期、总周数、周次校准偏移、每天节数、起止时间、时长、课间与午休；设置后课表查询可按周次过滤单双周并补齐上下课时间。

### 5.6 对话附件解析与本地音视频转写
`integrations/file_parser.py` 支持 PDF / Word(.docx) / PPT(.pptx) / Excel(.xlsx/.xlsm) / CSV / TXT / MD / JSON 等文本格式，以及 MP3 / WAV / M4A / MP4 等音视频（本地 faster-whisper 转写）；单文件上限 **50MB**，单会话最多 **12 个附件**、最多 **400 个附件切片**（`rag.py:51-52`）。解析在写入业务库前完成（`service/attachments.py`），音视频转写同步执行并首次下载模型（默认 `small`）。

### 5.7 教师工作台与 `app v11` 新增模块
- **课件 BLOB 存储**：`document_files.content`、`lecture_decks.pptx_blob` 为 SQLite BLOB，单文件 ≤50MB，无总量上限；解析文本进入检索，学生通过「课程资料」在线查看解析正文并下载原文件（`GET /api/documents/{id}/download`、`GET /api/lecture-decks/{id}/download`）。
- **教师课程 Agent**：绑定所授课程，支持自然语言出题、批改并生成讲解报告、生成课堂 PPT 讲稿（导出 `.pptx` / Markdown）。
- **AI 作业闭环**：草稿 → 发布并通知学生（`assignments`、`assignment_attempts`、`notifications`）→ 学生作答并在右侧「问课程 Agent」（`assignment_agent_logs`）→ 教师 Agent 批改。客观题服务端自动判分；简答题由模型评分，Prompt 使用 `<student_answer>` 标签隔离学生输入并声明忽略其中指令；评分失败时记录 `warning` 日志并回退关键词重合度，返回中带 `fallback` 标记。
- **资料缺口与自测**：拒答可一键反馈给任课教师（`question_gaps`），教师补充资料后标记已解决；课程自测基于当前 Agent 资料出题、服务端判分、错题自动进错题本（`quizzes`、`quiz_attempts`）。
- **管理员运维后台**：`AdminConsole.tsx` 独立界面，含平台概览、账号管理（启停/重置密码）、知识库运维（官方课程兜底维护、只读切片与向量覆盖）、模型与用量（平台默认检索模型 + 脱敏接入统计）、系统状态、审计日志。

### 5.8 兼容路由与占位模块
- `routes/corrections.py`、`routes/faqs.py`、`routes/platform_ops.py` 各 5 行、**0 个接口**；`service/container.py` 中 `retrieval_index`、`notifications`、`faq_reader`、`correction_closer` 仍为 `Null*Adapter`；`services` 表中的 `corrections`/`faqs` 表尚未被业务闭环使用。
- `app/web/views/*.js` 等经典脚本视图仅作历史兼容，现行 SPA 不依赖。

---

## 6. 数据存储与接口概览

### 6.1 SQLite 业务表（按功能域）

| 功能域 | 核心表与用途 |
|---|---|
| 内核与账号 | `core_accounts`、`core_sessions`、`account_profiles`（角色/改密/导览进度）、`app_secrets`（加密密钥）、`system_params`、`schema_migrations` |
| 课程与成员 | `courses`（含 `invite_code`、`visibility`）、`course_members`、`user_courses`、`user_course_chunks`、`workspaces`、`workspace_courses`、`workspace_custom_courses`、`workspace_notes`、`note_chunks` |
| 对话与引用 | `conversations`、`messages`、`message_citations`；**历史并存** `qa_records`、`qa_citations`（阶段 3/4 兼容路由使用） |
| 资料与向量索引 | `documents`、`chunks`、`document_files`（**课件 BLOB**）、`embedding_index`（记录签名与维度） |
| 课表与校历 | `timetable_entries`、`academic_terms`、`bell_schedules` |
| 模型与平台 | `model_providers`（个人配置）、`platform_providers`（平台默认检索模型） |
| 教学与反馈 | `conversation_attachments`、`attachment_chunks`、`question_gaps`、`quizzes`、`quiz_attempts`、`assignments`、`assignment_attempts`、`assignment_agent_logs`、`notifications`、`lecture_decks`（**讲稿 BLOB**） |
| 未闭环占位 | `corrections`、`faqs`（表已建，业务路由未落地） |

### 6.2 Qdrant 集合与退化机制
集合名由 `collection_name(signature, dim) = ws_{sha1(f"{signature}:{dim}")[:16]}` 生成，`signature = "p{provider_id}:{model}"`（`vector_store.py:14`、`rag.py:1545`），余弦距离；点 ID 由 `uuid5` 基于 `source_type:source_id` 稳定生成。检索时先由 SQLite 候选白名单限定可读范围，再用 Qdrant 分数参与融合；搜索异常统一返回空列表（表现为“证据不足拒答”）。切换不同维度或模型的向量会进入新集合，旧集合与已删切片向量不做物理清理。

### 6.3 接口概览（全部挂 `/api` 前缀）

| 路由文件 | 主要接口 |
|---|---|
| `core/auth/routes.py` | `POST /auth/login`、`/auth/logout`、`/auth/change-password`、`GET /auth/me` |
| `routes/agent.py` | `POST /auth/register`；`/settings/providers`（GET/POST/PUT/DELETE + `/{id}/test`）；`/agent/status`；`/onboarding`、`/onboarding/complete`；`/course-library`；`/custom-courses`；`/workspaces`、`/notes`；`/timetable` 及 `/settings`、`/parse`、`/import`、`/batch`；`/conversations/{id}/attachments`、`/conversations`、`/conversations/{id}/messages/stream` |
| `routes/courses.py` | `GET /courses` |
| `routes/management.py` | `/accounts`、`/courses`、`/courses/{id}/members`、`/courses/{id}/roster`（阶段 3/4 兼容） |
| `routes/documents.py` | `GET/POST /courses/{id}/documents`、`POST /courses/{id}/documents/file`、`GET /documents/{id}/download`、`POST /documents/purge`、`GET /documents/{id}`、`/retry`、`/review`、`/offline` |
| `routes/qa.py` | `GET /courses/{id}/search`、`POST /courses/{id}/qa`、`GET /courses/{id}/qa/history`（阶段 3/4 兼容） |
| `routes/teaching.py` | `GET/POST /teaching/courses`、`POST /courses/join`、`POST /gaps`、`GET /teaching/gaps`、`POST /teaching/gaps/{id}/resolve` |
| `routes/quiz.py` | `POST /quizzes/generate`、`GET /quizzes`、`POST /quizzes/{id}/submit`、`GET /quizzes/wrongs` |
| `routes/assignments.py` | `GET /assignments`、`GET /assignments/{id}`、`POST /assignments/{id}/publish|ask|submit|grade`、`GET /notifications`、`POST /notifications/{id}/read`、`/read-all` |
| `routes/lecture.py` | `GET /lecture-decks/{deck_id}/download` |
| `routes/admin.py` | `/admin/overview|accounts|audit|knowledge|models|system|platform-providers`（含状态、重置密码、测试、删除） |
| `routes/corrections.py` / `faqs.py` / `platform_ops.py` | 空占位，无接口 |

FastAPI 文档开关见 `core/http/app.py:137-139`：**非生产环境**开启 `GET /docs` 与 `GET /openapi.json`；`SMART_SYSTEM_ENV=production` 时两者均关闭（`None`）。统一响应格式为 `{"ok": true, "data": ..., "message": ...}` 或 `{"ok": false, "error": {"code", "message", "rule", "details"}}`；主要错误码：`VALIDATION_ERROR`(422)、`UNAUTHENTICATED`(401)、`FORBIDDEN`(403)、`NOT_FOUND`(404)、`CONFLICT`(409)、`CSRF_FAILED`(403)、`STORAGE_UNAVAILABLE`(503)、`INTERNAL_ERROR`(500)。

---

## 7. 安全机制与环境变量清单

### 7.1 已落地的安全机制
- **强密钥启动校验**（`app/config.py`）：非 demo/test 必须配置 ≥32 位、非占位串的 `SMART_SYSTEM_SECRET_KEY`，否则抛 `ConfigError` 拒启；demo/test 未配置时生成进程内临时随机密钥并打印警告。
- **SSRF 防护**（`integrations/url_guard.py`）：拦截非 http(s)、内嵌账密、环回/localhost、`169.254.0.0/16` 与 `fe80::/10` 云元数据、RFC1918 私网、IPv6 ULA、IPv4-mapped IPv6 及 DNS 解析到上述网段的地址；`SMART_SYSTEM_ALLOW_LOCAL_MODEL_URL=true` 可放开本机/私网模型（如 Ollama），**云元数据始终拦截**。
- **HTTP 客户端加固**（`service/model_gateway.py`）：四处请求均显式 `follow_redirects=False`、`trust_env=False`；连接/写入/池超时 5s，读取超时沿用 `SMART_SYSTEM_MODEL_TIMEOUT_SECONDS`（默认 60s）。
- **评分 Prompt 隔离**（`domain/rag/assignment.py`）：非空学生答案包裹 `<student_answer>...</student_answer>`，系统提示与学生提示均声明忽略其中指令；异常降级时记录 `warning` 日志并标记 `fallback`。
- **写锁收窄**：`POST /api/settings/providers/{id}/test` 已改用 `read_engine`（`routes/agent.py:137`）。
- 其他：PBKDF2-SHA256 密码哈希、Cookie 会话与 CSRF 双提交、API Key 加密与脱敏、审计日志只追加、生产要求 `COOKIE_SECURE=true` 且禁用 demo 模式。

### 7.2 环境变量清单（全部以 `SMART_SYSTEM_` 为前缀）

| 变量 | 默认值 | 行为 |
|---|---|---|
| `ENV` | `development` | `production`/`prod` 启用生产检查并关闭 `/docs`、`/openapi.json` |
| `DB_PATH` | `var/app.db` | 相对路径按项目根解析；`--db` 可覆盖 |
| `HOST` / `PORT` | `127.0.0.1` / `8010` | `serve --lan` 监听 `0.0.0.0` |
| `LOG_LEVEL` / `LOG_JSON` | `INFO` / `false` | 日志级别与 JSON 格式 |
| `SESSION_IDLE_MINUTES` / `SESSION_ABSOLUTE_HOURS` | `30` / `8` | 会话空闲与绝对有效期 |
| `COOKIE_SECURE` | `false` | 生产强制 `true` |
| `TRUST_PROXY` | `false` | 仅可信反向代理后启用 |
| `SCHEDULER_ENABLED` / `SCHEDULER_INTERVAL_SECONDS` | `true` / `60` | 定时清理任务开关与周期 |
| `PUBLIC_BASE_URL` | 空 | 外链/邀请码展示基址 |
| `CORS_ORIGINS` | `127.0.0.1:8080,localhost:8080` | 开发源白名单 |
| `DEMO_MODE` | `false` | 生产禁用；为 `seed_demo.py` 必需 |
| `INITIAL_ADMIN_ID` / `CREDENTIALS_PATH` | `admin` / `initial_admin_credentials.txt` | 初始管理员账号与一次性凭据文件 |
| `ENV_FILE` | `<repo_root>/.env` | 自定义 `.env` 路径 |
| `SECRET_KEY` | **无默认** | 生产/开发必填强随机密钥；demo/test 才可临时生成 |
| `ALLOW_LOCAL_MODEL_URL` | `false` | 放开本机/私网模型 URL；云元数据恒拦 |
| `QDRANT_PATH` / `QDRANT_URL` / `QDRANT_API_KEY` | `var/qdrant` / 空 / 空 | 本地嵌入或远程 Qdrant |
| `MODEL_TIMEOUT_SECONDS` | `60` | 模型读取超时（连接超时固定 5s） |
| `RETRIEVAL_TOP_K` / `RETRIEVAL_CANDIDATES` | `5` / `20` | 最终召回数与候选数 |
| `RERANK_ENABLED` | `true` | 是否启用可选重排 |
| `ASR_MODEL` / `ASR_MODEL_DIR` | `small` / `var/models/whisper` | 本地 whisper 模型规格与缓存目录 |

---

## 8. 测试与质量验证现状

| 验证项 | 记录 / 实测结果 | 状态 |
|---|---|---|
| 后端 pytest（app v11 交付记录） | `测试报告.md:73`：**102 passed** | 文档记载 |
| 后端 pytest（当前分支实测） | `python -X utf8 -m pytest -q`：**120 passed in 90.02s**（102 + 取消同名覆盖 2 + 新增 `test_light_hardening.py` 16） | **亲眼实测** |
| Python 编译检查 | `python -X utf8 -m compileall -q src scripts tests` 通过 | **亲眼实测** |
| Node 经典视图测试 | `node --test tests/*.cjs`：**8/8** | **亲眼实测** |
| 原型回归 | `node --test prototype/tests/*.cjs`：**64/64** | **亲眼实测** |
| 发布自检 | `python -X utf8 scripts/verify_release.py`：`RESULT=PASSED`、`DEV_DB_UNTOUCHED=true` | **亲眼实测** |
| 浏览器 E2E（Playwright + Edge） | `测试报告.md:26,78`：附件链路与 app v11 教学闭环通过，0 页面错误；使用本地假模型服务（8099） | 文档记载，本轮未重跑 |
| CI | `.github/workflows/ci.yml`：编译检查、pytest、Node、原型、发布自检 | 配置核实 |

**测试边界**：pytest 使用 `tmp_path` 独立库与确定性 `FakeGateway`（64 维特征哈希嵌入 + 固定流式回答），不访问外部模型；E2E 同样使用本地假模型替代真实大模型。

**尚未实测 / 未覆盖**：真实线上大模型效果与稳定性、长音视频真实转写（单测为 mock）、扫描版 PDF OCR 分支、多用户并发压测、移动端与跨浏览器、前端 `tsc --noEmit` 与临时构建对比（无 `node_modules` 时未执行）、生产 HTTPS 部署。

---

## 9. 已知限制、技术债与明确不做

### 已知限制与技术债
1. **SQLite 写锁内耗时调用**：除连接测试已改用 `read_engine` 外，部分对话、AI 作业、自测链路仍在 `BEGIN IMMEDIATE` 写事务内调用外部模型或向量库（如 `engine/rag.py`、`engine/assignments.py`、`engine/quiz.py`）；模型慢/超时期间会阻塞其他写请求。大块拆分留待后续迭代。
2. **BLOB 存储无总量上限**：`document_files.content` 与 `lecture_decks.pptx_blob` 直接存于 SQLite，单文件 ≤50MB，持续上传会放大 `var/app.db`、WAL 与热备体积。
3. **匿名注册仍可选 `teacher`**：`POST /api/auth/register` 无邀请码校验（`routes/agent.py:54`），因注册页未重构建，本轮未收紧；生产部署前建议前后端同步接入邀请码。
4. **预留占位**：`corrections.py`、`faqs.py`、`platform_ops.py`（0 接口）与 4 个 `Null*Adapter`；FAQ 维护、纠错闭环、运营看板与参数白名单未落地；`TASK-04` 承诺的 `scripts/evaluate.py`、`Dockerfile`、`docker-compose.yml` 未提交。
5. **历史迁移变更**：`app v3` 在 `1e7f874` 合并覆盖时由 `course_schedule` 变为 `parallel_module_contracts`，旧 `courses.schedule` 字段未保留；违反“已应用迁移只追加”原则。
6. **检索与解析细节**：拒答阈值 `0.16` 为经验值；Qdrant 搜索异常静默返回空、切换模型/维度会建新集合且旧向量不物理清理；长音视频转写同步执行、无时长上限与并发限流；`REFUSAL_TEXT` 中仍出现「工作区管理」旧称（现界面为「Agent 配置」）。
7. **重依赖顶层导入**：`integrations/vector_store.py` 等顶层导入 `qdrant_client` 等依赖，`pyproject.toml` / `requirements.txt` 无 extras 分层；缺依赖时导入应用与收集测试会直接失败。
8. **文档漂移**：`WORKFLOW.md`、`ADR-001`、`ADR-002`、`TEAM_WORKFLOW.md`、`TASK-01~04`、`AGENT_RAG_ARCHITECTURE.md` 与 `docs/DEPLOY_AND_OPS.md` 的局部旧界面名均保留作历史参考，以本文和[操作手册](USER_MANUAL.md)为准。

### 明确不做（P2 红线）
信用分、申诉、双重封禁、学生评价/低分关注、抽检、多版本精确下架过滤；平台统一提供对话模型（对话模型由用户自接）。
