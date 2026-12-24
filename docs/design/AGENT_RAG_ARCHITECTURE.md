# 课程 Agent 与 RAG 架构（app v11）

## 1. 产品定位

「知课」是一个面向课程学习的智能助手：

- **注册与账号**：学生 / 教师可在登录页自行注册（账号格式与密码强度校验），注册后用账号密码登录；管理员初始化与首登改密流程保留。
- **课程 Agent**：一个账号可拥有多个 Agent（底层沿用 `workspaces` 表与 `/api/workspaces` 接口）。每个 Agent 有自己的名称、所选课程、个人资料与课表开关；会话归属于 Agent。用户可在 Agent 配置中组合：
  - 官方课程（管理员 / 任课教师上传、审核、发布资料）；
  - 我的自定义课程（学生在「我的课程库」中自行添加的课内 / 课外课程，可粘贴大纲、笔记、补充材料）；
  - 来自课表的课程（已导入课表后自动识别，可一键加入课程库并选入 Agent）。
- **我的课程库**：统一展示官方课程、自定义课程与课表识别课程；自定义课程内容自动切片并写入向量索引，加入 Agent 后参与检索，引用标注 `我的课程 · <课程名>`。
- **个人资料**：Agent 内还可追加笔记 / 补充材料，检索时与课程资料一起生效，引用标注 `我的资料`。
- **对话附件（聊天框上传）**：主页输入框可直接上传 PDF / Word(.docx) / PPT(.pptx) / Excel(.xlsx) / TXT / MD / CSV 以及 MP3 / WAV / M4A / MP4 等音视频（≤50MB，单会话最多 12 个）。附件解析或本地 whisper 转写后切片，作为**当前会话**的临时资料参与检索与回答，引用卡片标注「对话附件」；跨会话不可见，删除附件或会话即失效。
- **课表与智能导入**：支持课表图片（本地 OCR 重建表格，视觉模型增强）、Excel（xlsx）、CSV / TXT / MD / JSON 与粘贴文本 / 表格；先返回识别预览，用户确认后批量入库。
- **校历与作息配置**：用户在任何导入方式（图片 / Excel / 文本 / 手动添加）之外，都可以在「我的课表 → 校历与作息」独立配置：第一周开始日期、学期总周数、周次校准偏移；每天节数、第一节课时间、每节课时长、课间休息、午休位置与时长。系统据此计算当前第几周、过滤单双周/起止周，并自动生成每节课的上下课时间。
- **首次使用新手导览**：新账号首次进入主界面自动显示 11 步导览（高亮真实界面元素并自动打开对应弹窗），可跳过当前步骤或一键跳过全部；完成/跳过状态按账号保存，熟练用户不再被重复打扰；侧栏「新手指引」可随时重看。
- **教师端课程 Agent（app v11）**：教师不需要跨课程组合，每门所授课程自动对应一个独立课程 Agent（`workspace_courses` 固定一门课、无课表）；教师可在工作台开设课程、上传课件文件（解析正文进入检索，原文件保留供学生预览与下载）、在课程 Agent 中说“根据我的课件出一份练习作业”生成并一键发布作业、说“帮我批改作业并统计错题生成讲解报告”完成批改与报告、说“根据课件生成 PPT 讲稿”导出可编辑 `.pptx`。
- **课件资料查看与下载（app v11）**：学生侧「课程资料」可按课程查看已发布资料的解析正文并下载原文件（Word/PDF/PPT/Excel/音视频等）；纯文本资料下载为 `.md`/`.txt`。
- **AI 作业与站内通知（app v11）**：教师在课程 Agent 中生成的作业草稿发布后，班级学生收到站内通知；学生在「课程作业」作答题，不会时可以边做边问课程 Agent（只基于本课程已发布资料回答，提问与引用被记录为 Agent 使用情况），提交后客观题自动判分、简答题由教师 Agent 批改；教师 Agent 汇总错题与 Agent 使用情况生成讲解报告。
- **课程表工具**：结构化课表不走向量检索，由 `timetable` 工具按自然语言日期（今天 / 明天 / 后天 / 周几 / 下周几 / 这周 / 下周）确定性查询，按当前周次过滤条目并结合作息补齐时间；同时回答“现在第几周”“午休多久”“一节课多久”“第X节几点”“一天几节课”等校历/作息问题。

## 2. 逻辑架构

```
React SPA (frontend/, 构建到 src/smart_system/app/web/spa/)
   │  JSON API + SSE + multipart 上传
FastAPI routes (app/api/routes/agent.py, core/auth/routes.py)
   │
AgentService (app/service/agent.py) ── ModelGateway (app/service/model_gateway.py)
TimetableImportService                     ├─ OpenAI 兼容 /chat/completions（流式 + 可选视觉）
 (app/service/timetable_import.py)         ├─ OpenAI 兼容 /embeddings
   ├─ 规则解析 (rag/timetable_import.py)    └─ HTTP /rerank（SiliconFlow 等）
   ├─ RapidOCR (integrations/ocr.py, 重建表格)
   ├─ openpyxl (xlsx)
   └─ 可选：视觉模型 / 文本结构化模型
RagEngine (app/domain/engine/rag.py)
   ├─ Agent / 课程库 / 自定义课程 / 会话 / 消息 / 引用
   ├─ 校历与作息设置、课表工具与批量导入
   ├─ academic.py（周次表达式解析 / 周次计算 / 作息生成 / 日期解析 / 校历作息问答）
   ├─ hybrid_retrieve (app/domain/rag/hybrid.py)
   │     BM25 + Qdrant 稠密分数 → RRF 融合 → 证据门控 → 可选重排
   ├─ QdrantVectorStore (app/integrations/vector_store.py)
   └─ SQLite（业务数据 + 检索索引签名）
```

## 3. 模型配置（设置页 / `model_providers` 表）

- 每位用户自行配置服务，不绑定厂商。`kind` 分三类：`chat`、`embedding`、`rerank`。
- 支持任意 OpenAI 兼容接口（DeepSeek、OpenAI、通义百炼、智谱、Kimi、SiliconFlow、Ollama、自定义）；Rerank 走通用 HTTP `/rerank`。
- API Key 使用 `SMART_SYSTEM_SECRET_KEY` 派生的 Fernet 密钥加密存储，接口只返回 `has_api_key` 与末 4 位掩码。
- 每类第一个配置自动设为默认，也可手动切换默认；支持「测试连接」。
- 未配置 `chat` 或 `embedding` 时，对话返回 `mode=setup_required` 并引导去设置页，不产生伪回答。
- 视觉增强：模型服务的 `extra.vision=true` 时，课表图片优先交给该对话模型做多模态识图；未开启或失败时回退本地 OCR；OCR 成功后若配置了对话模型，再用文本模型结构化 OCR 结果，最后回退确定性解析。

## 4. 检索与回答链路

1. 保存用户消息；若命中课表意图且 Agent 启用课表 → `timetable` 工具直接查询（按 `weekday` 过滤，可按课程名过滤），生成格式化回答。
2. 否则进入 RAG：
   - 候选集 = Agent 所选官方课程的已发布切片 + Agent 个人资料切片 + Agent 所选自定义课程切片 + **当前会话的对话附件切片**（`conversation_attachments` / `attachment_chunks`，按 `conversation_id` 隔离）。
   - Embedding 服务签名 `p<provider_id>:<model>`；缺失或签名变化时批量向量化并写入 Qdrant，同时记录 `embedding_index(source_type, source_id, signature, dim)`；`source_type` 支持 `document / note / custom / attachment`。
   - 稠密检索：Qdrant cosine 查询，过滤条件限定为当前 Agent：官方课程 `source_type=document & course_id in [...]`、个人资料 `source_type=note & workspace_id=...`、自定义课程 `source_type=custom & user_course_id in [...]`、对话附件 `source_type=attachment & conversation_id=当前会话`。
   - 关键词检索：对候选集计算 BM25（中文 bigram + 英文词）。
   - 融合：RRF + 归一化相关度 `0.6*cosine + 0.4*(0.55*bm25_norm + 0.45*overlap)`。
   - 证据门控：最高相关度 < 0.16 时拒答（`mode=refused`），不调用生成模型。
   - 可选重排：配置 `rerank` 服务时对候选片段重排并取 Top-K（`SMART_SYSTEM_RETRIEVAL_TOP_K`，默认 5）。
3. 组装系统提示词 + 最近 10 条会话历史 + 带编号的参考资料（官方课程 / 我的课程 / 个人资料 / 对话附件），调用流式对话模型；提示词要求仅基于资料、用 `[n]` 引用、支持跨课程综合、资料不足需说明。
4. SSE 事件：`meta`（模式、引用、Agent、工具元数据）→ 多个 `delta`（文本增量）→ `done`（消息 ID、标题、引用、追问建议）。生成结束后写入 `messages` 与 `message_citations`（含 `attachment_chunk_id`）。
5. 对话模型调用失败时保存错误提示并标记 `mode=error`，不编造答案。

### 对话附件解析与转写

- 上传走 `POST /api/conversations/{id}/attachments`：先在只读事务中校验会话归属、文件大小（≤50MB）与数量（≤12 个），再在事务外解析/转写（避免长时间占用 SQLite 写锁），最后写入 `conversation_attachments` 与 `attachment_chunks` 并尝试立即向量化（失败则下次检索懒索引）。
- 文档解析（`integrations/file_parser.py`）：`docx`（python-docx：标题 `##`、段落、表格行 `|` 拼接）、`pdf`（pypdf 按页 `[第 N 页]`，无文字页用嵌入图片走 RapidOCR）、`pptx`（python-pptx：文本框、表格、备注，按 `[幻灯片 N]`）、`xlsx`（openpyxl 只读模式，多工作表前 2000 行）、`csv/tsv`（自动嗅探分隔符与编码）、`txt/md/json/html`（UTF-8 / UTF-16 BOM / GB18030）。
- 音视频：`faster-whisper` 本地转写（CPU int8、beam=2，默认 `small` 模型，模型缓存 `var/models/whisper`，`SMART_SYSTEM_ASR_MODEL` / `SMART_SYSTEM_ASR_MODEL_DIR` 可配，首次下载自动走 `hf-mirror.com`）；输出 `[mm:ss] 文本` 分段，视频直接读取音轨；模型不可用或未识别到语音时返回 422 与可读原因，不保存半成品。

### 教师课程 Agent 与教学工具（app v11）

- **工作区规则**：`RagEngine.list_workspaces` 发现账号为教师时，按 `teaching_courses` 为每门所授课程自动创建/复用 Agent（名称=课程名、单课程、`include_timetable=false`）；`create_workspace` / `delete_workspace` 对教师直接拒绝（`PR-05`），`update_workspace` 只允许改名、改课表开关与维护个人资料，禁止改绑课程或混入自定义课程。
- **工具路由**：`prepare_chat` 在教师课程 Agent（工作区绑定单门本人讲授课程）中先判断意图：
  - `is_assignment_grade_intent` → `teacher_grade_reply`（批改 + 报告）；
  - `is_assignment_generate_intent` → `teacher_generate_assignment`（出题草稿）；
  - `is_lecture_intent` → `teacher_generate_lecture`（PPT 讲稿）。
  工具都要求已配置 chat + embedding；`course_retrieve` 仅检索该课程已发布切片（与常规 RAG 共用懒索引/混合检索/可选重排）。其他问题继续走常规 RAG。
- **作业数据结构**：`assignments.questions_json` 保存 `[{id,type,stem,options,answer_index,explanation,points,source_index,citation,reference_answer}]`；`public_assignment_questions` 下发给学生时移除答案/解析/参考答案。`assignment_attempts` 保存 `answers_json`、客观分/总分、`agent_used`、`agent_logs_json`、`grading_json`；`assignment_agent_logs` 保存作答期间每次 Agent 提问（题号、问题、回答、模式、引用 JSON）。
- **批改与报告**：`POST /assignments/{id}/grade`（以及教师对话中的批改工具）对 `submitted` 提交逐份处理：短答调用对话模型输出 `[{index,score,comment}]`，不可解析时回退 `grade_short_fallback` 关键词覆盖率；`build_grading_report` 输出 Markdown（概览、分数分布、逐题错误率与错题名单、Agent 使用统计、教学建议），同步写入 `assignments.report_md/report_json`。
- **PPT 讲稿**：`integrations/pptx_export.py` 基于 python-pptx 生成 16:9 讲稿（标题页 + 内容页要点 + 备注页逐页讲稿），`lecture_decks` 保存 `slides_json` 与 `.pptx` 二进制；`GET /lecture-decks/{id}/download?format=pptx|md` 仅创建者可下载。
- **课件文件**：`CourseFileService` 在事务外解析上传文件（复用 `file_parser`），`DocumentEngine.create_file_document` 写入资料与切片并调用 `save_document_file` 保存原始二进制；`GET /documents/{id}/download` 依据课程可见性/管理权限返回原文件或生成的文本。
- **索引一致性**：`ContentRepository.delete_chunks` / `delete_document` 会同步删除 `embedding_index` 中相应 `document` 切片记录；`RagEngine._embed_and_index` 在维度元数据缺失/不一致或检索向量维度不符时强制重建候选向量，避免 SQLite 复用主键导致的陈旧索引问题。

### 课程可见性与成员校验（app v11 权限补丁）

- **规则**（`rules.can_view_course`）：管理员可见全部课程；学生 / 教师必须具有对应角色的课程成员关系才能查看课程内容。`visibility=public` 只决定「课程库可发现 + 学生无需邀请码直接加入」，**不再**允许非成员读取资料或使用课程 Agent。
- **发现与加入分离**（`rules.can_discover_course`）：`GET /api/course-library` 对未加入学生仍列出公开课（`joined=false, can_join=true`），学生可 `POST /api/courses/join {course_id}` 直接加入；加入后 `GET /api/courses` 才会出现该课程，`/api/courses/{id}/documents`、`/api/documents/{id}`、`/api/documents/{id}/download`、作业列表/详情/提问/提交与 Agent 选课才可用。
- **强制校验点**：
  - `require_visible_course`（资料列表/详情/下载、按课程 QA、缺口提交等）→ 非成员 403（`BR-11`）；
  - `_validate_workspace_courses` / `_visible_courses` → Agent 只能选择已加入课程；
  - `RagEngine.retrieve`、`course_retrieve` → 对工作区中引用的官方课程再按 `_visible_courses` 过滤（防止历史工作区遗留非成员公开课）；
  - `AssignmentEngine._require_student_access` → 作业全部学生端接口要求课程学生成员关系；
  - 前端 `WorkspaceModal` 将未加入课程置灰并提示到「我的课程库」加入；「课程资料」仅展示已加入课程。

## 5. 校历、作息与课表智能解析

- **文本 / 表格**（`app/domain/rag/timetable_import.py`）：
  - 逐行格式：`周一 1-2节 数据库原理 教A101 张老师 1-16周`；
  - 制表符 / 逗号表格：识别含至少两个星期列的 header 行，按列映射星期、按行前导单元格提取节次 / 时间 / 周次；
  - 单元格多行文本（`课程名 / 地点 / 教师`）、OCR 分行文本、JSON 数组（大模型输出）均支持；
  - 规则解析失败且有对话模型时，将文本交给模型输出严格 JSON 数组再标准化。
- **图片**（`app/integrations/ocr.py`）：RapidOCR 返回带坐标文本框 → 找星期表头行 → 按 x 中心划分星期列 → 用第一列节次标签确定纵向区块 → 逐格拼接文本并输出 TSV 表格，再交给表格解析器。无表格结构时退化为按 y/x 排序的纯文本；仅当 OCR 为空或开启视觉模型时才走多模态兜底。
- **Excel**：openpyxl 只读加载各工作表，单元格矩阵直接走表格解析；无法解析时按文本表格交模型结构化。
- **导入流程**：`/timetable/parse` 或 `/timetable/import` 只返回预览（含 `source`、`used_model`、`warnings`、`entries`）；前端确认后调用 `/timetable/batch` 批量写入 `timetable_entries`（按课程名 / 星期 / 节次 / 时间 / 地点去重，单次最多 200 条）。
- **校历与周次计算**（`domain/rag/academic.py`）：
  - 校历保存学期名称、第一周开始日期（`YYYY-MM-DD`）、总周数、周次校准偏移；
  - `term_week_info(term, date)` 按“第 1 周 = 开始日期起 7 天，之后每 7 天 +1 周”计算，返回 `active / before / ended / unconfigured` 与当前周次；学期外不伪造周次；
  - 周次表达式按子句解析并展开：`1-16`、`第1-8周`、`1,3,5-7`、`1-8周(单)`、`9-16周(双)`、`单周/双周`、`每周/全周`、`1-16周(除3,5)`、`(每2周)`；单双周按子句独立处理，无法识别的表达式保守回退为全周。
- **作息时间生成**：每天节数（1-16）、第一节课时间、每节课时长（25-180 分钟）、课间休息（0-60 分钟）、午休位置（0 表示不设午休，或第 N 节后）与午休时长（0-300 分钟）。生成算法逐节累加：普通节次后加课间，指定的午休节次后加午休；若结束时间超过 24:00 拒绝保存。保存后 `periods_json` 存每节 `{period, start, end}`，并在接口中返回午休起止时间。
- **课表问答**：
  - `resolve_target` 解析今天/明天/后天/大后天/周X/下周X/本周X/这周/下周，得到目标日期与星期；
  - 日查询按目标日期的校历周次过滤 `timetable_entries.weeks`，并根据作息表补齐条目未填写的 `start_time/end_time`（按起止节次查表）；
  - 整周查询输出周一到周日每天课程与“无课”状态；
  - 校历/作息问答支持：现在第几周、什么时候开学、午休多久、一节课多久、第X节几点、一天几节课、几点上课/下课、完整作息时间表；
  - 未配置校历或作息时，日查询仍返回按星期匹配的课程，但会明确提示“未按周次过滤/未补齐时间”，并给出到「我的课表 → 校历与作息」设置的引导。

## 6. 数据模型（APP_V11）

| 表 | 用途 |
|---|---|
| `model_providers` | 用户模型服务配置（加密 Key） |
| `workspaces` / `workspace_courses` | Agent（原工作区）与所选官方课程（多对多） |
| `user_courses` / `user_course_chunks` | 我的自定义课程与内容切片（按账号隔离） |
| `workspace_custom_courses` | Agent 与自定义课程关联（多对多） |
| `workspace_notes` / `note_chunks` | Agent 个人资料及切片 |
| `embedding_index` | 向量索引签名/维度，支持 `document / note / custom / attachment` |
| `conversations` / `messages` / `message_citations` | 会话、消息与引用（含 `custom_chunk_id`、`attachment_chunk_id`） |
| `conversation_attachments` | 对话附件：会话、账号、文件名、类型、大小、状态、字符数、切片数、详情 JSON（页数/时长/语言等）、时间 |
| `attachment_chunks` | 对话附件切片：附件、账号、会话、切片序号、文本 |
| `timetable_entries` | 结构化课表（星期、节次、时间、地点、教师、周次） |
| `academic_terms` | 校历：学期名称、第一周开始日期、总周数、周次校准偏移（每账号一条当前学期） |
| `bell_schedules` | 作息时间：每天节数、第一节时间、每节时长、课间、午休位置/时长、生成的每节起止时间（每账号一条当前作息） |
| `account_profiles`（扩展） | 账号角色/昵称；`tour_completed_version` / `tour_completed_at` 记录新手导览完成状态与时间 |
| `platform_providers` | 平台默认检索模型：`kind`（embedding / rerank）、名称、协议类型、Base URL、API Key 密文、模型名、extra、启用标记、更新时间 |
| `courses.invite_code` | 教师课程邀请码（8 位，唯一部分索引），教师自助开课生成，学生凭码加入 |
| `question_gaps` | 资料缺口反馈：课程、学生、问题、补充说明、状态（open / resolved）、解决人与时间 |
| `quizzes` | 基于课程资料生成的测验：账号、工作区、标题、主题、题目 JSON（含答案、解析、出处引用） |
| `quiz_attempts` | 自测作答记录：测验、账号、得分、总数、每题选择与对错 JSON |
| `documents`（扩展） | 课程资料增加 `file_name` / `mime` / `file_size`，标记是否上传了原始课件文件 |
| `document_files` | 课件原始文件二进制（`document_id` 主键、`content` BLOB、`created_at`），用于学生下载与在线预览 |
| `assignments` | AI 作业：课程、教师、工作区、标题、说明、题目 JSON、状态（draft/published/closed）、讲解报告与统计 JSON、时间 |
| `assignment_attempts` | 学生作业提交：答卷 JSON、得分/总分、客观分/客观总分、状态（submitted/graded）、`agent_used` 与提问摘要、逐题批改 JSON、提交/批改时间 |
| `assignment_agent_logs` | 学生作答期间向课程 Agent 的提问记录：作业、学生、题号（可空）、问题、回答、模式、引用 JSON、时间 |
| `notifications` | 站内通知：账号、类型（assignment/submission 等）、标题、正文、`link_json`（如作业 ID）、已读时间、创建时间 |
| `lecture_decks` | 教师课堂 PPT 讲稿：账号、课程、工作区、标题、`slides_json`、文件名、大小、`.pptx` 二进制、创建时间 |

Qdrant collection 命名 `ws_<sha1(signature:dim)[:16]>`，point payload 包含 `source_type/source_id/course_id/user_course_id/workspace_id/document_id`；本地模式目录由 `SMART_SYSTEM_QDRANT_PATH` 指定。

## 7. API 一览（前缀 `/api`）

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/auth/register` | 公开注册（student / teacher，无需 CSRF，重复账号 409） |
| POST | `/auth/login`、`/auth/logout`、`/auth/change-password` | 登录、退出、改密（原有） |
| GET/POST | `/settings/providers` | 列出（脱敏）/新增模型服务 |
| PUT/DELETE | `/settings/providers/{id}` | 更新 / 删除 |
| POST | `/settings/providers/{id}/test` | 连接测试 |
| GET | `/agent/status` | 当前账号模型配置就绪状态 |
| GET | `/course-library` | 官方课程 + 我的自定义课程 + 课表识别建议 |
| POST/PUT/DELETE | `/custom-courses`、`/custom-courses/{id}` | 自定义课程增改删（自动切片） |
| GET/POST | `/workspaces` | 列出（无则自动建默认 Agent）/新建（可带 `custom_course_ids`） |
| PUT/DELETE | `/workspaces/{id}` | 更新 / 删除 |
| POST | `/workspaces/{id}/notes`、PUT/DELETE `/notes/{id}` | 个人资料增改删 |
| GET | `/timetable` | 列出课表 |
| GET/PUT | `/timetable/settings` | 读取 / 保存校历与作息配置（返回当前周次、学期状态、默认模板） |
| GET | `/onboarding` | 当前账号的新手导览状态（已完成/版本/当前版本） |
| GET | `/admin/overview` | 管理员：平台概览统计与最近审计（非管理员 403） |
| GET | `/admin/accounts` | 管理员：账号列表（含角色、状态、Agent/会话/消息/自定义课程数量） |
| POST | `/admin/accounts/{id}/status` | 管理员：停用 / 启用账号（立即失效会话，不可停用当前管理员） |
| POST | `/admin/accounts/{id}/reset-password` | 管理员：重置密码并返回一次性临时密码（不写审计详情） |
| GET | `/admin/audit` | 管理员：审计日志（`limit`、`q` 按操作人/动作/对象搜索） |
| GET | `/admin/knowledge` | 管理员：知识库快照（资料状态分布、切片与向量覆盖、课程与自定义课程列表） |
| GET | `/admin/models` | 管理员：模型服务按类型统计与服务列表（接口地址脱敏，不含 API Key） |
| GET | `/admin/system` | 管理员：运行环境、SQLite、Qdrant、检索参数快照 |
| GET | `/admin/platform-providers` | 管理员：平台默认向量/重排配置（掩码）与预设 |
| PUT | `/admin/platform-providers/{kind}` | 管理员：保存平台默认 embedding/rerank 服务（留空 Key 保留原值） |
| POST | `/admin/platform-providers/{kind}/test` | 管理员：测试平台默认模型连接 |
| DELETE | `/admin/platform-providers/{kind}` | 管理员：移除平台默认模型 |
| GET | `/teaching/courses` | 教师：我的授课课程（含邀请码、资料与学生统计） |
| POST | `/teaching/courses` | 教师：自助开课并生成邀请码 |
| POST | `/courses/join` | 学生：凭邀请码加入课程，或直接加入公开课 |
| POST | `/gaps` | 学生：反馈课程资料缺口（校验课程可见、幂等去重） |
| GET | `/teaching/gaps` | 教师：自己所授课程 / 管理员：全部资料缺口 |
| POST | `/teaching/gaps/{id}/resolve` | 教师：标记资料缺口已补充解决 |
| POST | `/quizzes/generate` | 生成基于 Agent 课程资料的单选自测（题目不含答案） |
| GET | `/quizzes` | 我的测验历史与最近/最佳得分 |
| POST | `/quizzes/{id}/submit` | 提交答案，服务端判分并返回解析与出处 |
| POST | `/conversations/{id}/attachments` | 上传对话附件（PDF/Word/PPT/Excel/TXT/音视频，≤50MB，解析/转写后切片入会话检索） |
| GET | `/conversations/{id}/attachments` | 列出当前会话附件（含类型、切片数、时长/语言等详情） |
| DELETE | `/conversations/{id}/attachments/{attachment_id}` | 删除附件并清理向量索引 |
| GET | `/quizzes/wrongs` | 错题本（按题干去重聚合历次错题） |
| POST | `/onboarding/complete` | 标记导览完成或跳过（写审计；之后不再自动弹出） |
| POST | `/timetable`、PUT/DELETE `/timetable/{id}` | 单条课表增改删 |
| POST | `/timetable/parse` | 文本 / 表格 JSON 智能解析预览 |
| POST | `/timetable/import` | multipart 上传图片 / Excel / CSV 等解析预览 |
| POST | `/timetable/batch` | 确认批量导入解析结果 |
| GET/POST | `/conversations`、PUT/DELETE `/conversations/{id}` | 会话管理 |
| GET | `/conversations/{id}/messages` | 历史消息与引用 |
| POST | `/conversations/{id}/messages/stream` | 发送消息并 SSE 流式返回 |
| POST | `/courses/{id}/documents/file` | 教师上传课件文件（multipart，≤50MB；自动解析切片并保存原文件供下载） |
| GET | `/documents/{id}/download` | 下载/预览课程资料（原文件或生成的 md/txt；`?inline=1` 内联） |
| GET | `/assignments` | 学生：已加入课程的已发布作业与我的作答状态；教师：我所授课程的作业与提交统计 |
| GET | `/assignments/{id}` | 作业详情：学生端题目不含答案并附我的作答/批改结果与提问记录；教师端含全部提交与报告 |
| POST | `/assignments/{id}/publish` | 教师发布作业并通知班级学生 |
| POST | `/assignments/{id}/ask` | 学生作答期间向课程 Agent 提问（基于本课程已发布资料，记录使用情况；提交后不可再问） |
| POST | `/assignments/{id}/submit` | 学生提交作业（客观题自动判分，简答题等待教师 Agent 批改） |
| POST | `/assignments/{id}/grade` | 教师批改全部提交并生成错题统计与讲解报告 |
| GET | `/notifications`、`POST /notifications/{id}/read`、`POST /notifications/read-all` | 站内通知列表、单条已读、全部已读 |
| GET | `/lecture-decks/{id}/download` | 下载课堂 PPT 讲稿（`format=pptx` 默认或 `md`；仅创建者） |

所有需登录的写接口沿用会话 Cookie + `X-CSRF-Token` 双提交校验；所有查询与修改均校验账号对 Agent / 课程 / 自定义课程 / 会话的归属与可见性。`/auth/register` 与 `/auth/login` 无需 CSRF。

## 8. 前端

- 目录：`frontend/`（React 18 + Vite + TypeScript + Framer Motion + lucide-react + react-markdown）。
- 开发：`npm run dev`（代理 `/api` 到 `127.0.0.1:8010`）；构建：`npm run build`，产物输出到 `src/smart_system/app/web/spa/`，由 FastAPI `/` 直接托管。
- 页面：
  - 登录 / 注册（登录/注册 Tab 切换、学生/教师身份、注册成功回填账号）与首登改密；
  - 主界面：侧栏（当前 Agent 切换、新建 Agent、新对话、会话搜索/重命名/删除、我的课表、我的课程库、模型服务设置）、对话区（流式打字、Markdown/表格/代码/公式、引用卡片、追问、复制、配置提示）；
  - Agent 配置弹窗：Agent 名称、来自我的课表、我的自定义课程（快速新建）、官方课程、课表开关、个人资料（教师端为只读绑定课程 + 备课补充资料）；
  - **课程作业**（`AssignmentsModal.tsx`）：左侧作业列表（未作答/已提交/已批改），右侧作答区（单选、简答、提交按钮）+ 「不会？问课程 Agent」侧栏（按题提问并展示回答与引用，记录到 Agent 使用情况）；批改后展示成绩、逐题对错/得分/解析/出处；
  - **课程资料**（`CourseMaterialsModal.tsx`）：按课程列出教师发布的资料，可在线查看解析正文并下载原文件/文本；
  - **教师工作台**（`TeachingModal.tsx`）：开课、邀请码、在线编写/上传课件文件（解析并保留原文件）、资料发布与下载、课程作业列表（发布、批改并生成报告、查看讲解报告）、学生名单、资料缺口处理；
  - **通知与聊天工具卡片**：侧栏铃铛显示未读通知，点击条目跳转作业/工作台；教师课程 Agent 回复下方渲染「AI 作业草稿（发布给全班学生）」与「PPT 讲稿（下载 PPT / 下载讲稿）」卡片；
  - 我的课程库弹窗：官方课程、课表识别课程一键加入、自定义课程增改删（名称/代码/学期/简介/资料笔记）；
  - 课表弹窗：「课程表 / 校历与作息」两个 Tab。课程表 Tab 顶部显示未配置提示横幅或当前校历/作息状态；支持图片 / Excel 拖拽上传、文字/表格粘贴解析、识别预览、确认批量导入、手动添加与已录入列表。校历与作息 Tab 提供学期名称、第一周开始日期、总周数、周次校准，以及每天节数、第一节课时间、每节课时长、课间、午休位置/时长表单，实时预览每节起止时间与午休段；支持 Esc 关闭；
  - 模型设置弹窗（原有）；
  - **运维后台**（`AdminConsole.tsx`）：管理员专属整页界面，与普通学生/教师界面完全分流；浅色侧栏 + 暖白卡片，六个分区：平台概览（6 张统计卡、最近操作时间线、运维入口）、账号管理（搜索/停用启用/重置密码）、知识库运维（切片与向量覆盖卡、资料状态分布、官方课程与自定义课程只读表、兜底新增课程）、模型与用量（三类服务统计与脱敏服务表）、系统状态（环境/数据库/向量库/检索参数快照）、审计日志（搜索表格）；`/api/auth/login` 与 `/api/auth/me` 返回 `role` 后由 `App.tsx` 按 `role === 'admin'` 切换；「模型与用量」含平台默认检索模型配置面板；
  - **新手导览**（`OnboardingTour.tsx`）：首次进入自动弹出（`/api/onboarding` 未完成时），11 步覆盖 Agent 切换、新对话、会话记录、课表导入、校历与作息、课程库、Agent 配置、模型设置、对话输入；遮罩高亮真实目标 + 自适应气泡，自动在各步骤打开/关闭对应弹窗，支持跳过此步/跳过教学/上一步/下一步/Esc、键盘方向键与进度条；完成后持久化，侧栏「新手指引」可随时重看。各弹窗顶部说明精简为一行摘要，详细操作交给导览。

## 9. 部署说明

- **SQLite 上线**：单实例部署（Uvicorn）可用，已启用 WAL、`busy_timeout`；部署时挂载持久化磁盘并定期用 `scripts/backup.py` 备份。多实例 / 高并发写入时再迁移 PostgreSQL。
- **Qdrant**：默认本地嵌入模式（`var/qdrant`，单进程独占）；生产建议设置 `SMART_SYSTEM_QDRANT_URL` 连接独立 Qdrant 服务并配置 `QDRANT_API_KEY`。
- **密钥**：生产必须设置 `SMART_SYSTEM_SECRET_KEY`、`SMART_SYSTEM_ENV=production`、`SMART_SYSTEM_COOKIE_SECURE=true` 并启用 HTTPS。
- **模型 Key**：不在 `.env` 中保存，由每位用户在设置页填写，加密入库。
- **课表 OCR**：`rapidocr-onnxruntime`、`pillow`、`openpyxl`、`python-multipart` 已列入 `requirements.txt` / `pyproject.toml`；无 GPU 的纯 CPU 环境可运行（单张课表图片约数秒）。如部署环境不安装 OCR 依赖，图片导入会提示未安装，并在配置了视觉模型时回退到视觉模型识别。


## 10. 调研参考与许可证说明

实现校历/作息/周次前调研了以下开源课程表项目（源码已下载到工作区 `research_repos/`，仅用于阅读参考，未整体引入其依赖或复制大段代码；本项目的 Python 实现为独立编写）：

| 项目 | 许可证 | 借鉴点 |
|---|---|---|
| [LumarisTeam/curriculum](https://github.com/LumarisTeam/curriculum) | MIT | 周次表达式按子句展开（单双周/排除/区间）、`weeks` 存展开后整数集合、作息 `TimeSlot` 模型 |
| [eastyou/timetable](https://github.com/eastyou/timetable) | MIT | 周次 `1-16` / `1,3,5-8` 解析与时间比例模型 |
| [Ricraft/wakeup-schedule](https://github.com/Ricraft/wakeup-schedule) | MIT | 学期开始日期 + 当前周推算、`TimeSlot` 时间段（节次→起止时间）、多时间表思路 |
| [KaiwenGan/syllabus-to-ics](https://github.com/KaiwenGan/syllabus-to-ics) | MIT | `term.first_monday` + 总周数、`periods` 节次作息、单双周/节假日处理与“缺失信息不猜测”的原则 |
| [ClassIsland/ClassIsland](https://github.com/ClassIsland/ClassIsland) | GPL-3.0 | 仅参考“上课 / 课间休息 / 分割线”时间点建模思想，不复制任何源码 |
| [DeepslateQAQ/LibCourseSchedule](https://github.com/DeepslateQAQ/LibCourseSchedule) | LGPL-3.0-or-later | 仅了解多格式统一模型与能力边界，不复制源码 |
