# smart_system

面向课程学习的智能问答与知识检索系统。当前版本在阶段 0–4 基础上提供 **注册登录 + 课程 Agent + 我的课程库 + 智能课表导入 + RAG 知识库**：

- 学生 / 教师可自行注册账号并登录（保留管理员初始化与首登改密流程）；
- **平台默认免费检索模型**：运维在后台统一接入免费的向量模型（`BAAI/bge-m3`）与重排模型（`BAAI/bge-reranker-v2-m3`，硅基流动免费模型，只需实名后的 API Key）；学生 / 教师**无需配置向量与重排**，只需在设置里接入自己的对话模型即可开始 RAG 问答。个人在设置里添加同类型服务后自动覆盖平台默认（个人配置优先）；
- **资料缺口反馈闭环**：当课程资料不足以回答时，系统拒答而不是硬编；学生可一键把问题和对应课程反馈给任课老师，老师在「教师工作台」查看缺口并补充资料后标记已解决——这是通用模型没有的“课程资料持续补齐”机制；
- **课程自测与错题本**：基于当前 Agent 的课程资料生成 3–5 道带资料出处的单选题，提交后服务端判分并给出逐题解析与引用片段；答错的题自动进入错题本，支持历史测验重做；
- **教师自助开课 · 学生邀请码加入**：教师账号在「教师工作台」自助开设课程、生成邀请码、上传并发布课程资料（在线编写或上传课件文件）；学生在「我的课程库」输入邀请码或直接加入公开课；课程资料沉淀为 DeepSeek 拿不到的校本知识，并有据可查；
- **教师端课程 Agent 与教学工具（app v11）**：教师端**一门所授课程自动对应一个独立课程 Agent**（不做跨课程组合）。在课程 Agent 里可以直接说：「根据我的课件和讲稿，出一份本节课相关的练习作业」→ 生成作业草稿并在卡片上「发布给全班学生」；「帮我批改这些作业，并统计错题情况，生成讲解报告」→ 自动批改简答、统计每题错误率与错题名单、汇总 Agent 使用情况并生成讲解报告；「根据我的课件和讲稿，生成一份上课用的 PPT 讲稿」→ 生成逐页要点 + 讲稿备注，可下载 `.pptx` 或 Markdown；
- **课件资料可看可下（app v11）**：教师工作台上传 PDF / Word / PPT / Excel / 文本 / 音视频课件后自动解析为可检索资料并**保留原文件**；学生侧「课程资料」可按课程在线查看解析正文、下载原始课件文件（纯文本资料下载为 `.md`/`.txt`）；
- **AI 作业闭环（app v11）**：教师发布作业后班级学生收到站内通知；学生在「课程作业」作答，不会的题可在作答页右侧直接问课程 Agent（只依据本课程已发布资料回答），提问会被记录为 Agent 使用情况；提交后客观题自动判分、简答题由教师 Agent 批改，学生可看到成绩、逐题解析与出处，教师可查看错题统计与讲解报告；
- **管理员 = 平台运维后台**：管理员登录后进入独立的「运维后台」（平台概览 / 账号管理 / 知识库运维 / 模型与用量 / 系统状态 / 审计日志），不进入学生对话界面；职责收窄为账号处置（停用、启用、重置密码，临时密码只展示一次）、知识库切片与向量覆盖巡检、**平台默认免费向量/重排模型配置**、模型接入脱敏统计、系统状态核对、审计查看，以及兜底维护官方课程目录。普通用户完全自助且看不到后台入口；公开注册只允许学生 / 教师，管理员仅由部署初始化或后台创建；
- 学生账号可创建多个课程 Agent（工作区）：从官方课程、自定义课程、课表识别出的课程中选择组合，跨课程检索、对比与串联并给带引用来源的回答；教师账号的课程 Agent 按所授课程自动创建（一门课一个，不能跨课程组合）；
- 「我的课程库」支持用户自定义添加课内 / 课外课程并粘贴大纲、笔记或补充资料（自动切片、向量化，检索时标注「我的课程」）；也可把课表识别出的课程一键加入课程库；
- 课表支持**图片（PNG/JPG/WebP，本地 OCR 重建表格，配置视觉模型后自动增强）、Excel（xlsx）、CSV/TXT/JSON 与粘贴文本/表格**的智能解析，先预览确认再批量导入；支持个人资料（笔记/补充材料）；
- **首次使用导览**：新账号首次进入自动弹出 11 步高亮教学（Agent 切换、新对话、会话记录、课表导入、校历与作息、课程库、Agent 配置、模型设置、提问回答），支持「跳过此步」「一键跳过教学」「上一步/下一步」；完成或跳过后按账号持久化，不再自动弹出；侧栏「新手指引」可随时重看。
- **校历与作息设置**（「我的课表 → 校历与作息」）：配置第一周开始日期、学期总周数、周次校准偏移，以及每天节数、第一节课时间、每节课时长、课间休息、午休安排；系统自动生成每节上下课时间。课表问答会按当前周次过滤（支持 `1-16周`、`1-8周(单)`、`9-16周(双)`、`1,3,5-7`、每周、排除周次等），自动补齐上下课时间，并回答“现在第几周”“明天有什么课”“这周有什么课”“午休多久”“一节课多久”“第5节几点上课”“一天几节课”等问题；
- 模型服务由用户在「模型服务设置」中自行接入：支持 DeepSeek、OpenAI、通义百炼、智谱、Kimi、SiliconFlow、Ollama 及任意 OpenAI 兼容对话/Embedding 接口与 Rerank 接口；
- 检索采用 Qdrant 向量库 + BM25 + RRF 融合 + 证据门控 + 可选重排，无足够依据时明确拒答。
- **主页对话附件**：聊天输入框左侧回形针或拖拽即可上传 **PDF / Word(.docx) / PPT(.pptx) / Excel(.xlsx) / TXT / MD / CSV** 及 **MP3 / WAV / M4A / MP4** 等音视频（单文件 ≤50MB，单会话 ≤12 个）；文档直接解析、音视频用本地 whisper 转写，作为当前会话的临时资料参与检索并带「对话附件」引用作答。

## 本地运行

需要 Python 3.11+。前端需要 Node.js 20+（仅重新构建前端时需要，仓库已包含构建产物）。课表图片识别使用本地 OCR（`rapidocr-onnxruntime`，已离线随包安装）。以下命令使用已激活的 Python 虚拟环境。

```bash
python -m pip install -r requirements.txt
python run.py init-db
python run.py init-admin
python run.py doctor
python run.py serve --port 8010
```

访问 `http://127.0.0.1:8010/`。初始管理员凭据写入 `initial_admin_credentials.txt`，首次登录后需改密并重新登录。需要演示课程、演示账号与示例资料时，按[部署与运维](docs/DEPLOY_AND_OPS.md)运行 `scripts/seed_demo.py`。

没有账号可先在登录页切换到「注册」创建学生 / 教师账号。登录后**只需**进入「模型服务设置」接入自己的**对话模型**（向量与重排由平台默认免费模型提供，个人配置可覆盖）；教师可在左侧「教师工作台」开课并发布资料，学生在「我的课程库」用邀请码加入课程；再在「我的课表」「我的课程库」准备资料，最后在「当前 Agent」下拉菜单中「新建 Agent」并勾选要一起学习的课程，即可开始对话。

### 前端开发与构建

```bash
cd frontend
npm install
npm run build        # 产物输出到 src/smart_system/app/web/spa/
npm run dev          # 可选：本地开发服务器（代理 /api 到 8010）
```

### 测试与发布自检

```bash
python -m pytest -q
node --test tests/frontend.test.cjs tests/frontend_content.test.cjs
python -X utf8 scripts/verify_release.py
```

详细架构、数据模型和 API 见 [Agent 工作区与 RAG 架构](docs/design/AGENT_RAG_ARCHITECTURE.md)（文档已同步覆盖 app v11 的注册、课程库、自定义课程、课表识图导入、校历与作息、新手导览、管理员运维后台、平台默认免费检索模型、教师自助开课与学生邀请码加入、资料缺口反馈闭环、课程自测与错题本、主页对话附件上传与音视频转写问答、教师课程 Agent 与 AI 作业闭环、课堂 PPT 讲稿、课件预览下载）。

> 主页对话输入框支持直接上传 **PDF / Word(.docx) / PPT(.pptx) / Excel(.xlsx) / TXT / MD / CSV** 以及 **MP3 / WAV / M4A / MP4** 等音视频文件（≤50MB，单会话最多 12 个），系统会解析（音视频用本地 whisper 转写）后基于附件内容回答并给出「对话附件」引用。

## 项目导航

- [系统架构设计报告](系统架构设计报告.md)（app v11 总体架构、模块、流程、数据、接口、安全与部署设计）
- [测试报告](测试报告.md)（app v11 测试环境、95 项后端测试、前端/原型测试、发布自检、端到端实测与缺陷记录）
- [Agent 工作区与 RAG 架构](docs/design/AGENT_RAG_ARCHITECTURE.md)（详细能力说明、数据模型与 API 列表）
- [部署与运维](docs/DEPLOY_AND_OPS.md) · [成员对接](docs/HANDOFF.md) · [项目文档索引](docs/README.md)
- [团队并行工作流（Phase 0 冻结）](docs/TEAM_WORKFLOW.md)与[基线对齐 ADR](docs/ADR-001-baseline-alignment.md)
- [TASK-01 认证/资料流水线](docs/tasks/TASK-01-auth-doc-pipeline.md) · [TASK-02 检索问答/SSE/纠错](docs/tasks/TASK-02-rag-qa-engine.md) · [TASK-03 原生前端](docs/tasks/TASK-03-web-frontend.md) · [TASK-04 平台运营/交付](docs/tasks/TASK-04-platform-ops.md)
- `src/smart_system/` 包含业务应用（`app/`）和通用内核（`core/`）。
- `scripts/` 包含启动、演示数据、备份、评测和发布自检脚本。
- `tests/` 包含后端和前端测试；`prototype/` 与定稿需求文档为只读归档。

## 并行开发约定

- 4 条功能分支：`feature/auth-doc-pipeline`（陈景标）、`feature/rag-qa-engine`（沈家炜）、`feature/web-frontend`（陈高阳）、`feature/platform-ops`（刘建修），均从最新 `main` 重切。
- 共享文件已冻结：`src/smart_system/app/domain/ports.py`、`app/storage/migrations.py`、`app/service/container.py`、`app/api/app.py`、`app/api/schemas_content.py`、`app/domain/rules.py`、`core/http/app.py`、`core/config.py` 等；各分支只改自己任务书的 Writable 清单。
- 任何契约（端口签名、迁移、路由前缀、错误码、参数白名单）变更必须先提协调 PR，并同步 [ADR-001](docs/ADR-001-baseline-alignment.md) 与任务书；禁止直接 push `main`。
- 只读归档：`需求规格说明书.md`、`A-需求分析质量验证报告.md`、`B-AI智能体使用验证报告.md`、`attachments/`、`prototype/`、`docs/ADR-001-baseline-alignment.md`。
- 禁止提交 `*.db`、`*.db-wal`、`*.db-shm`、`data/chroma/`、`storage/documents/` 真实文件、真实 `.env` 与真实 API Key；禁止实现 P2（信用分、申诉、双重封禁、学生评价/低分关注、抽检、多版本精确下架过滤）。
