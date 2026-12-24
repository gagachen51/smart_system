# 变更记录

## 未发布

### 修复：未加入课程的学生可查看教师资料 / 作业（app v11 权限补丁）

- **问题**：`can_view_course` 对学生放行 `visibility=public` 的非成员，导致未加入课程的学生在「课程资料 / 课程库 / Agent 选课 / 检索问答」中可读取公开课的教师资料（公开课在演示数据与教师开课选项中存在）；作业接口本身已要求成员关系，但课程资料与课程 Agent 使用仍存在绕过成员校验的入口。
- **权限收紧**：`can_view_course` 改为「管理员或课程成员」才可见；`can_discover_course` 新增并仅用于课程库发现（未加入学生仍可看到公开课、`joined=false / can_join=true`，点「直接加入公开课」或 `POST /api/courses/join {course_id}` 加入）。新增/收紧的校验点：
  - `GET /api/courses`：学生只返回已加入课程；
  - `GET /api/courses/{id}/documents`、`GET /api/documents/{id}`、`GET /api/documents/{id}/download`、`POST /api/courses/{id}/documents/file`、`/api/qa/*`、缺口提交：非成员 403；
  - `POST/PUT /api/workspaces` 选课：`_validate_workspace_courses` 仅允许已加入课程；
  - `RagEngine.retrieve` 与 `course_retrieve`：对工作区引用课程按 `_visible_courses` 二次过滤，历史遗留的非成员课程不再参与检索；
  - 作业列表/详情/作答/提问/提交继续要求课程学生成员关系（`_require_student_access`）。
- **前端**：Agent 配置中未加入的课程置灰并提示「请先在『我的课程库』加入」；「课程资料」空状态、课程库弹窗、开课可见性选项（公开课=无需邀请码直接加入，加入后可见资料）文案同步调整。
- **测试**：`test_courses_api.py` 更新可见性规则并新增 `test_course_discoverability_rule`（5 组）与 `test_public_course_content_requires_membership`；`test_documents_api.py`、`test_gaps_and_quiz.py`、`test_platform_and_teaching.py` 改为「加入后访问」断言；`test_assignments.py` 增加非成员通知/作业访问断言；全量 pytest 102 项通过，`verify_release.py` PASSED。
- **文档**：README、CHANGELOG、`docs/design/AGENT_RAG_ARCHITECTURE.md`、`docs/DEPLOY_AND_OPS.md`、`docs/README.md`、`系统架构设计报告.md`、`测试报告.md` 同步。

### 教学闭环（教师端）：课件预览下载 + 课程 Agent 出题/批改/PPT 讲稿 + 学生 AI 作业（app v11）

让系统同时服务师生：教师端不再只是“开课 + 发资料”，而是每门课一个课程 Agent 承担出题、批改、备课；学生端从“问资料”延伸到“做作业并边做边问 Agent”。

- **课件文件上传 · 学生查看与下载**：`POST /api/courses/{course_id}/documents/file`（multipart，≤50MB，复用 `file_parser` 解析 docx/pdf/pptx/xlsx/txt/md/csv 与音视频转写）在事务外解析，`DocumentEngine.create_file_document` 写入资料/切片并把原文件存入新表 `document_files`（`documents` 增加 `file_name/mime/file_size`）；`GET /api/documents/{id}/download` 按课程可见性/管理权限返回原文件（`?inline=1` 预览，UTF-8 文件名），纯文本资料生成 `.md`/`.txt`。教师工作台新增「上传课件文件（可下载原文件）」模式、资料行下载按钮；学生端新增「课程资料」入口（`CourseMaterialsModal.tsx`）按课程在线预览解析正文并下载课件。
- **教师端：一门课一个课程 Agent**：`RagEngine.list_workspaces` 为教师按所授课程自动创建/复用单课程 Agent（`include_timetable=false`）；`create_workspace` / `delete_workspace` 对教师拒绝（`PR-05`），`update_workspace` 禁止改绑课程/混入自定义课程，仅可改名与维护备课补充资料；`WorkspaceModal.tsx` 教师模式只读展示绑定课程与提示；`App.tsx` 教师欢迎语/建议/输入占位符改为出作业、批改报告、生成讲稿场景。
- **AI 作业闭环**（表 `assignments` / `assignment_attempts` / `assignment_agent_logs` / `notifications`）：
  - 教师对课程 Agent 说「根据我的课件和讲稿，出一份本节课相关的练习作业」→ `teacher_generate_assignment` 用本课程已发布资料检索片段（`course_retrieve`）让对话模型输出严格 JSON（5 单选 + 2 简答，含 `source_index`），`parse_assignment_payload` 校验后生成草稿；回复附带「AI 作业草稿」卡片，点击「发布给全班学生」→ `POST /api/assignments/{id}/publish` 发布并逐条写站内通知。
  - 学生端侧栏铃铛未读数与通知面板、侧栏「课程作业」入口（`AssignmentsModal.tsx`）：`GET /api/assignments` 只返回已加入课程的已发布作业，题目经 `public_assignment_questions` 去除答案/解析/参考答案；作答页右侧可「问课程 Agent」（`POST /api/assignments/{id}/ask`，仅基于本课程已发布资料，记录提问/回答/模式/引用，提交后不可再问）；`POST /api/assignments/{id}/submit` 校验必答、客观题即时判分、记录 `agent_used` 与提问摘要并通知教师。
  - 教师对课程 Agent 说「帮我批改这些作业，并统计错题情况，生成讲解报告」→ `teacher_grade_reply` 批量批改（简答由对话模型按 JSON 评分，解析失败回退关键词覆盖率评分），`build_grading_report` 统计提交数/平均分/最高最低分/逐题错误率/错题名单/Agent 使用情况生成讲解报告（Markdown）存库并返回，同时通知学生；`POST /api/assignments/{id}/grade` 与教师工作台「批改并生成报告」「查看讲解报告」共用同一逻辑；学生端作业详情显示成绩、逐题对错/得分/解析/出处与自己的提问记录。
- **课堂 PPT 讲稿**：教师对课程 Agent 说「根据我的课件和讲稿，生成一份上课用的 PPT 讲稿」→ `teacher_generate_lecture` 检索本课程资料让模型输出逐页 JSON（title/bullets/notes），`integrations/pptx_export.py`（python-pptx）生成 16:9 可编辑 `.pptx`（含备注讲稿），保存 `lecture_decks`；回复附带讲稿卡片，`GET /api/lecture-decks/{id}/download?format=pptx|md` 仅创建者可下载。
- **路由与装配**：新增 `routes/assignments.py`、`routes/lecture.py`；`AppEngine` 引擎数 8 → 10（新增 `AssignmentEngine`、`LectureEngine`）；OpenAPI 64 路径 / 83 操作 → 76 路径 / 95 操作。
- **修复与加固**：删除资料切片/资料时同步清理 `embedding_index`（此前 `delete_chunks` 不清理，SQLite 复用切片 ID 时可能命中陈旧签名/维度导致检索报 “Embedding dimension changed”）；`_embed_and_index` 支持 `force=True` 重建，维度元数据不一致或检索维度不匹配时自动重建全部候选向量，同一批返回维度不一致时报错。
- 迁移：app v11（`document_files`、`assignments`、`assignment_attempts`、`assignment_agent_logs`、`notifications`、`lecture_decks`；`documents` 新列）。测试：新增 `tests/test_assignments.py` 6 项（课程 Agent 规则与跨课程限制、作业全链路：出题→发布→通知→作答→问 Agent 记录→提交→批改报告、讲稿生成与 .pptx 下载、缺少模型/资料提示、课件上传→发布→学生预览下载/越权与格式校验），迁移测试升至 app v11；全量 pytest 95 项通过。
- 文档：README、CHANGELOG、`docs/design/AGENT_RAG_ARCHITECTURE.md`、`docs/DEPLOY_AND_OPS.md`、`docs/README.md`、`系统架构设计报告.md`、`测试报告.md` 同步至 app v11；删除「设置弹窗退出卡住」遗留项（用户确认该问题不存在）。

### 文档补全：系统架构设计报告 + 测试报告（app v10）

- 新增根目录 [系统架构设计报告](系统架构设计报告.md)：系统上下文与分层架构、模块与引擎组合、RAG / 对话附件 / 课表校历 / 模型服务 / 教师开课与自测等关键流程、app v10 数据模型（34 张业务表 + 迁移演进）、接口分组（64 条路径 / 83 个操作）、安全设计、部署架构、关键设计取舍、版本演进与非功能局限，含 mermaid 图与代码规模统计。
- 新增根目录 [测试报告](测试报告.md)：测试环境（本地 Windows / Python 3.13 / Node 22 / Edge，CI ubuntu-latest Python 3.12 / Node 24）、测试策略、执行汇总（pytest 89、Node 8、原型 64、发布自检 PASSED、GitHub Actions CI 成功、浏览器端到端 5 附件实测）、89 项用例明细、需求覆盖矩阵、缺陷与处理记录（含 7 条本阶段修复项）、遗留问题与测试结论。
- 同步文档索引：`README.md`、`docs/README.md` 增加当前版本交付文档入口，`docs/HANDOFF.md` 更新接手入口与前端说明，`docs/verification/TEST_REPORT.md`、`TEST_PLAN.md`、`docs/design/SDD.md`、`API_CONTRACT.md` 增加历史基线说明并指向新报告；`docs/DEPLOY_AND_OPS.md` 与 `docs/design/AGENT_RAG_ARCHITECTURE.md` 保持 app v10 现状。

### 主页对话附件：上传文档 / 音视频并基于它回答（feature/rag-qa-engine，app v10）

主页聊天输入框新增附件能力：Word / PDF / PPT / Excel / TXT / CSV / MD 与 MP3 / WAV / M4A / MP4 等文件直接上传，系统会解析（音视频本地语音转写）成可检索文本，并作为**当前会话的临时资料**参与混合检索与引用回答。

- **解析模块** `integrations/file_parser.py`：`docx` 用 python-docx（段落 + 标题 + 表格）、`pdf` 用 pypdf（按页提取，扫描件回退 RapidOCR 页面图片）、`pptx` 用 python-pptx（文本框 / 表格 / 备注）、`xlsx` 用 openpyxl（多工作表前 2000 行）、`csv/tsv/txt/md` 自动识别编码（UTF-8 / UTF-16 BOM / GB18030）；旧版 `.doc/.ppt/.xls` 与 `.wma/.avi` 给出明确另存提示。单文件上限 50MB、单会话最多 12 个附件、单附件最多 400 个切片。
- **音视频转写**：`faster-whisper`（CPU int8，beam=2）本地转写，默认 `small` 模型（中文技术名词识别明显优于 tiny，如 N log N / 快速排序均能正确转写）缓存于 `var/models/whisper`（低配可设 `SMART_SYSTEM_ASR_MODEL=tiny`，`SMART_SYSTEM_ASR_MODEL_DIR` 改目录，首次下载自动走 `hf-mirror.com` 镜像，约 460MB）；输出带 `[mm:ss]` 时间戳的分段文本，MP4 等视频直接抽取音轨。
- **会话级检索融合**：上传即切片写入 `attachment_chunks`，`embedding_index` 扩展 `source_type='attachment'`；`RagEngine.retrieve` 加入当前会话附件候选，Qdrant 过滤条件限定 `source_type=attachment & conversation_id=当前会话`，与课程资料一起做 BM25 + 稠密 RRF 融合、证据门控与可选重排；片段作为「对话附件」进入提示词，引用卡片标注来源类型为对话附件；跨会话互不可见，删除附件或会话立即失效。
- **接口**：`POST /api/conversations/{id}/attachments`（multipart 上传，解析与转写在事务外执行，失败返回 422 与可读原因）、`GET /api/conversations/{id}/attachments`、`DELETE /api/conversations/{id}/attachments/{attachment_id}`；`POST /api/conversations/{id}/messages/stream` 请求体新增可选 `attachment_ids`，用户消息 `meta.attachments` 记录本轮附件；`GET /api/conversations/{id}/messages` 返回 `attachments` 与 `attachment_chunk_id`。
- **前端**：输入框左侧回形针按钮 + 多选文件 / 拖拽上传（支持整个输入区投放、拖拽高亮提示）；「本轮附件」芯片显示文件类型、切片数或转写状态，可逐个移除；解析中显示进度芯片；发送消息自动带上附件 ID，空输入时可直接发送让 AI 总结附件；消息气泡下展示附件名，引用卡片显示「对话附件」；无会话时上传会自动新建会话。
- 测试：新增 `tests/test_attachments.py`（docx 上传→检索→提示词含附件→引用→会话隔离→删除失效、pptx/xlsx/csv/md/pdf 多格式解析、格式/大小/空文件/配额校验、跨账号 404、ASR 转写与模型不可用提示、无向量服务时懒索引），迁移测试更新到 app v10。

### 差异化深化：资料缺口反馈闭环 + 课程资料自测与错题本（feature/rag-qa-engine，app v9）

围绕“为什么学生不直接问 DeepSeek”新增两项通用对话没有的能力：

- **资料缺口反馈闭环**：新增 `question_gaps` 表。拒答（`mode=refused`）回答下方出现「反馈资料缺口给老师」，学生选择当前 Agent 内的官方课程、确认问题与补充说明后提交；同一学生对同一课程同一问题的未解决反馈幂等去重。接口：`POST /api/gaps`（学生，校验课程可见性）、`GET /api/teaching/gaps`（教师看自己所授课程 / 管理员看全部）、`POST /api/teaching/gaps/{id}/resolve`（教师只能处理自己的课程）。前端：`GapModal.tsx` + 教师工作台新增「学生反馈的资料缺口」列表与「已补充资料」按钮。
- **课程资料自测与错题本**：新增 `quizzes` / `quiz_attempts` 表与纯函数模块 `domain/rag/quiz.py`。`POST /api/quizzes/generate` 用当前 Agent 课程检索片段让对话模型出 3–5 道单选题（严格 JSON 校验、答案不下发）；`POST /api/quizzes/{id}/submit` 服务端判分并返回逐题解析与出处引用；`GET /api/quizzes/wrongs` 聚合历次作答错题（按题干去重）；`GET /api/quizzes` 列出测验历史与最佳/最近得分。前端 `QuizModal.tsx` 与侧栏「课程自测」入口：主题输入、题量选择、作答、判分、解析、出处、错题本、历史重做。
- 测试：新增 `tests/test_gaps_and_quiz.py`（缺口提交/去重/越权/教师隔离/处理、自测出题答案不泄露/判分/错题本/重做/跨用户隔离/无对话模型报错、解析函数校验），迁移测试更新到 app v9。

### 平台默认免费检索模型 + 教师自助开课/学生加入课程（feature/rag-qa-engine，app v8）

**围绕“为什么用户不直接问 DeepSeek”补齐差异化**

- **平台默认免费向量/重排模型（零配置 RAG）**：新增 `platform_providers` 表（embedding / rerank）与运维后台「模型与用量」配置面板：预置硅基流动免费 `BAAI/bge-m3` / `BAAI/bge-reranker-v2-m3`，支持保存、测试连接、启用/停用、移除、API Key 加密保存与掩码显示。
- **个人配置优先、平台默认兜底**：`provider_runtime` 先取用户默认服务，没有则回落平台默认（仅 embedding / rerank）；对话模型继续由用户自己接入。`/api/settings/providers` 返回 `platform_defaults`；`/api/agent/status` 增加 `embedding_source` / `rerank_source` 并据此判定就绪；设置页增加平台默认提示与覆盖说明，聊天页待配置提示区分“只差对话模型”。
- 新增运维接口：`GET /api/admin/platform-providers`、`PUT /api/admin/platform-providers/{kind}`、`POST /api/admin/platform-providers/{kind}/test`、`DELETE /api/admin/platform-providers/{kind}`（均校验 `role=admin`，审计不记密钥）。
- **教师自助开课**：新增 `GET/POST /api/teaching/courses`；教师创建课程自动成为授课教师并生成 8 位邀请码（`courses.invite_code` + 唯一索引）；前端新增「教师工作台」弹窗：开课表单、我的课程、邀请码复制、上传并发布资料（Markdown / 纯文本自动切片）、资料状态与已加入学生列表。
- **学生加入课程**：新增 `POST /api/courses/join`（`code` 邀请码不区分大小写 / `course_id` 仅公开课可直接加入，重复加入幂等）；`/api/course-library` 官方课程新增 `joined` / `can_join` 字段；前端「我的课程库」增加邀请码输入框、公开课直接加入按钮与已加入标签。
- 测试：新增 `tests/test_platform_and_teaching.py`（平台默认模型配置/掩码/个人覆盖/状态与检索引用、教师开课/发布/学生邀请码与公开课加入/越权与重复校验），迁移测试更新到 app v8。

### 运营后台深化为运维后台（feature/rag-qa-engine，无新迁移）

- 后台定位从“管理员管理课程”改为“平台运维”：导航为 平台概览 / 账号管理 / 知识库运维 / 模型与用量 / 系统状态 / 审计日志；官方课程移到「知识库运维」下作为教师自助开课前的兜底内容维护。
- 新增只读运维接口（均校验 `role=admin`）：
  - `GET /api/admin/knowledge`：资料状态分布、总切片/已发布切片、文档/笔记/自定义课程向量化条数、官方课程（教师/学生数、资料与切片覆盖）、用户自定义课程列表；
  - `GET /api/admin/models`：按对话/向量/重排统计服务数量与账号数，服务列表返回脱敏后的接口地址（去掉 userinfo、query）；
  - `GET /api/admin/system`：运行环境、SQLite 文件大小/日志模式/Schema 版本、Qdrant 接入方式与位置、检索与超时参数。
- 前端 `AdminConsole.tsx` 重做为六个分区：知识库视图（4 张覆盖卡 + 资料状态分布 + 官方课程只读表 + 自定义课程列表 + 折叠式新增课程表单）、模型视图（三类统计 + 脱敏服务表）、系统视图（2×2 快照卡片 + 备份/部署提示）。
- 测试：`tests/test_admin_console.py` 新增运维快照测试（知识库结构、模型统计与地址脱敏、系统参数、非管理员 403、响应不含 API Key）。

### 管理员收窄为运营后台（feature/rag-qa-engine，无新迁移）

- 管理员登录后进入独立「运营后台」（`frontend/src/AdminConsole.tsx`），不再进入学生聊天界面；普通学生 / 教师界面不变，也不显示后台入口。
- 后台四个分区：平台概览（账号/课程/资料/Agent/会话/消息/模型服务统计 + 最近审计）、账号管理（搜索、停用/启用、重置密码；停用立即踢下线并禁止登录，重置后的临时密码只展示一次且首次登录强制改密；不可停用当前登录的管理员）、官方课程（新增、切换公开/仅选课可见）、审计日志（按操作人/动作/对象搜索）。
- 新增管理员专属接口：`GET /api/admin/overview`、`GET /api/admin/accounts`、`POST /api/admin/accounts/{id}/status`、`POST /api/admin/accounts/{id}/reset-password`、`GET /api/admin/audit`；均校验 `role=admin`，非管理员返回 403；账号处置写审计日志（不记录临时密码）。
- 登录与 `/api/auth/me` 返回的 `user` 增加 `role` 与 `display_name`（由业务档案解析），供前端分流管理员后台。
- 注册接口仍只允许 `student` / `teacher`，管理员仅能由部署初始化或后台创建。
- 测试：新增 `tests/test_admin_console.py`（概览与角色守卫、停用/启用/重置密码/审计筛选、管理员维护官方课程而学生越权 403）。

### 首次使用新手导览（feature/rag-qa-engine，app v7）

- 新增 app v7 迁移：`account_profiles` 增加 `tour_completed_version` 与 `tour_completed_at`，按账号记录导览完成状态。
- 新增接口 `GET /api/onboarding`（返回是否完成、已完成版本、当前导览版本）与 `POST /api/onboarding/complete`（`completed`/`skipped`，写审计日志）；完成或跳过后同一账号不再自动弹出。
- 前端新增 `OnboardingTour` 组件：11 步高亮遮罩 + 自适应定位气泡（Framer Motion 动画、窗口缩放/滚动跟踪、移动端目标不可见时自动居中退化）；支持「跳过此步」「跳过教学」「上一步 / 下一步」「完成导览」、进度条以及 Esc/←/→ 键盘操作。
- 导览步骤自动打开并走查对应界面：当前 Agent 切换 → 新对话 → 会话记录/搜索 → 我的课表（智能导入）→ 校历与作息（自动切到设置 Tab）→ 我的课程库 → Agent 配置 → 模型服务设置 → 对话输入与引用溯源 → 完成；每步退出时自动恢复/关闭对应弹窗。
- 首次登录按 `/api/onboarding` 状态自动弹出；侧栏底部新增「新手指引」入口可随时重看并带未完成提示点；完成/跳过后持久化。
- 将各弹窗顶部冗长功能说明精简为一行摘要，详细操作交给导览与「新手指引」。
- 测试：新增 `test_onboarding_state_is_per_account_and_persists`（初始状态、跳过/完成持久化、跨账号隔离、非法参数校验），迁移测试更新到 app v7。

### 校历、作息时间与周次感知课表（feature/rag-qa-engine，app v6）

- 新增 app v6 迁移：`academic_terms`（第一周开始日期、总周数、周次校准偏移）与 `bell_schedules`（作息名称、第一节课开始时间、每节时长、课间休息、午休位置与时长、每天节数、生成的每节起止时间）。
- 新增 `GET/PUT /api/timetable/settings`：独立保存校历与作息配置；返回当天日期、当前教学周/学期状态（未配置 / 未开学 / 进行中 / 已结束）与默认模板。
- 新增周次表达式解析（`domain/rag/academic.py`）：支持 `1-16`、`第1-16周`、`1,3,5-7`、`1-8周(单)`、`9-16周(双)`、`单周/双周`、`每周/全周`、`1-16周(除3,5)`、`(每2周)` 等，按子句展开并对异常表达式保守回退为全周。
- 课表问答升级：「明天/今天/周X/下周X/本周X」按真实日期与校历计算当前周次，按条目周次过滤（单双周/起止周生效）；学期外明确提示“不在教学周内”；新增「这周/下周有什么课」整周概览；按作息时间自动补齐每节课上下课时间；新增作息问答（现在第几周、午休多久、一节课多久、第X节几点、一天几节课、几点上课/下课、完整作息时间表）；未配置校历/作息时给出明确引导提示。
- 前端「我的课表」新增「课程表 / 校历与作息」Tab 与未配置提示横幅；校历表单支持学期名称、第一周开始日期、总周数、周次校准；作息表单支持每天节数、第一节课时间、每节课时长、课间、午休位置与时长，并实时预览作息表与午休段；支持 Esc 关闭。
- 调研并参考成熟开源课表项目（仅借鉴思路与公开数据模型，代码为本项目独立 Python 实现）：curriculum（MIT，周次按子句展开）、eastyou/timetable（MIT，周次/时间建模）、WakeUp Schedule（MIT，学期开始日期+当前周+多时间表）、syllabus-to-ics（MIT，first_monday+periods）、ClassIsland（GPL-3.0，仅参考“上课/课间/分割线”时间点思想，不复制代码）。
- 测试：新增周次表达式与作息生成单测、校历/作息配置接口测试、周次过滤与作息问答测试、未配置提示测试；迁移测试更新到 app v6。

### 注册、课程库、Agent 配置与课表识图导入（feature/rag-qa-engine，app v5）

- 账号：新增公开注册接口 `POST /api/auth/register`（学生 / 教师角色，密码强度策略与账号格式校验，重复账号 409）；前端登录页新增「登录 / 注册」切换与注册表单，注册成功回到登录并预填账号。
- 课程库：新增 `user_courses` / `user_course_chunks` / `workspace_custom_courses`（app v5），支持用户自定义课内 / 课外课程、粘贴大纲笔记（自动切片并参与 RAG，引用类型 `custom` 标注「我的课程」）；新增 `GET /api/course-library`、`POST/PUT/DELETE /api/custom-courses`；前端新增「我的课程库」弹窗（官方课程、课表识别课程、自定义课程管理）。
- Agent 配置：工作区界面全面改为「Agent」语义，支持新建 / 配置 Agent 时从「来自我的课表」「我的自定义课程」「官方课程」中勾选组合，课表识别课程可一键加入课程库并选入 Agent；支持快速新建自定义课程并选中。
- 课表智能导入：新增 `POST /api/timetable/parse`（文本 / 表格 / JSON 智能解析）、`POST /api/timetable/import`（图片 / Excel / CSV / TXT 上传，先预览）、`POST /api/timetable/batch`（批量确认导入）；图片通过本地 RapidOCR 识别并按星期表头 / 节次重建表格，配置 `extra.vision` 的视觉模型可优先识图并在 OCR 失败时兜底；支持 xlsx（openpyxl）与制表符 / 逗号表格。
- 前端课表弹窗改版：上传 / 拖拽课表图片或 Excel、粘贴文字解析、识别结果预览（可删除错误条目）、来源标签与警告提示、确认批量导入。
- 引用与消息：`message_citations` 新增 `custom_chunk_id`，`embedding_index` 支持 `custom` 来源；Qdrant 检索过滤器同步支持工作区自定义课程。
- 测试：新增注册登录、课程库权限、自定义课程 RAG 引用、课表文本 / 表格 / Excel / 图片 OCR 导入测试（`tests/test_agent_rag.py`）；迁移测试更新到 app v5。
- 依赖：新增 `python-multipart`、`openpyxl`、`pillow`、`rapidocr-onnxruntime`。

### Agent 与 RAG 大改版（feature/rag-qa-engine，app v4）

- 新增“总 Agent + 课程工作区 + 会话”模型：工作区可组合多门课程与个人资料，自动创建默认工作区；支持跨课程联合检索与引用溯源。
- 新增模型服务设置中心：用户自行配置对话 / Embedding / Rerank 服务（DeepSeek、OpenAI、通义百炼、智谱、Kimi、SiliconFlow、Ollama 及任意 OpenAI 兼容接口），API Key 加密入库并掩码返回，支持连接测试与默认切换。
- 新增 Qdrant 向量存储（本地持久化或远程服务）+ BM25 关键词检索 + RRF 融合 + 证据门控 + 可选重排的混合 RAG 链路；文档切片与个人资料笔记按当前 Embedding 服务签名自动索引。
- 新增 SSE 流式对话接口 `/api/conversations/{id}/messages/stream`：意图路由（课程问答 / 课表查询 / 需配置提示）、证据不足拒答、引用卡片、追问建议。
- 新增个人课表结构化数据的增删改查与“明天有什么课”等课表工具问答；工作区可添加个人资料（笔记/补充材料）并参与检索。
- 新增 React 18 + Vite + TypeScript + Framer Motion 前端（`frontend/`，构建产物 `src/smart_system/app/web/spa/`）：登录/首登改密、工作区侧栏、流式对话、引用来源、模型设置、工作区与资料管理、课表管理，响应式适配；原有经典前端视图保留在静态目录中。
- 新增 `app` v4 迁移（workspaces / workspace_courses / workspace_notes / note_chunks / embedding_index / model_providers / conversations / messages / message_citations / timetable_entries）。
- 新增后端测试 `tests/test_agent_rag.py`（provider 配置、工作区与资料、课表问答、跨课程 RAG 引用、拒答与配置引导）。

### 阶段 0–4 基线

- 统一项目名称为 `smart_system`，按需求、设计和验证归类阶段文档，启动脚本收拢到 `scripts/`。
- 阶段 4：新增账号与课程管理（管理员创建账号/课程、名册单条与批量管理，教师维护本人授课课程；越权 403，重复导入幂等、非法批次整批拒绝）。
- 阶段 4：新增课程资料（md/txt 上传与切分、待审核/发布/驳回/下架/重试/过期清理；未发布资料对非管理员不可见；写审计）。
- 阶段 4：新增检索与问答（只检索已发布切片、结果上限、覆盖率阈值拒答、引用快照与本人历史记录）。
- 阶段 4：前端新增“课程资料”“检索问答”两个视图（经典脚本，沿用会话 Cookie 与 CSRF）；`seed_demo.py` 扩展演示账号、成员与资料；新增 `app` v2 迁移与测试（pytest 59 项、Node 8 项）；同步更新 SRS/API 契约/SDD/测试计划/测试报告/ADR-002。

## 0.1.0 · 2026-12-17

- 起用 Smart System 项目包，整理阶段 0–3 的交付基线和成员对接文档。
- 用真实课程模型和课程成员关系替换模板业务示例，交付认证、首登改密、课程权限过滤与 Web 课程页。
- 提供演示课程初始化、数据库诊断与备份恢复自检，覆盖课程权限和前端渲染。
