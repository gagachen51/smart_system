# 部署与运维（阶段 3 + 阶段 4）

## 本地环境

Python 3.11+，推荐使用虚拟环境。PowerShell 可用 `py -3 -m venv .venv` 创建，再执行 `.\.venv\Scripts\Activate.ps1` 激活。Bash 可执行 `python3 -m venv .venv` 和 `source .venv/bin/activate`。安装及启动见[项目首页](../README.md)。

环境配置采用 `SMART_SYSTEM_` 前缀，以 `.env.example` 为索引。服务默认绑定 `127.0.0.1:8010`，数据库默认位于 `var/app.db`。也可用 `python run.py --db <path> <command>` 指定隔离数据库。

快捷启动命令为 PowerShell 的 `.\scripts\start-web.ps1` 或 Bash 的 `./scripts/start-web.sh`。

## 演示课程、账号与资料

PowerShell

```powershell
$env:SMART_SYSTEM_DEMO_MODE = 'true'
python scripts/seed_demo.py
Remove-Item Env:SMART_SYSTEM_DEMO_MODE
```

Bash

```bash
SMART_SYSTEM_DEMO_MODE=true python scripts/seed_demo.py
```

脚本插入带 `DEMO-` 前缀的两门课程（`DEMO-CS102` 数据库原理·选课可见、`DEMO-SE101` 软件工程·公开）、3 个演示账号（`demo-teacher`、`demo-student`、`demo-student-2`，密码 `Passw0rd!`）、3 条成员关系、3 份示例资料（2 份已发布、1 份待审核）与 6 个切片；可重复执行，第二次运行时资料与切片新增数为 0。登录 `demo-teacher` 可在“课程资料”页审核/上传，登录 `demo-student` 可在“检索问答”页检索与提问（`DEMO-CS102` 仅演示学生可见；`DEMO-SE101` 为公开课——未加入学生在课程库可见并可无需邀请码直接加入，加入后才能查看资料与使用课程 Agent）。

阶段 4 的页面为“课程列表 / 课程资料 / 检索问答”三个视图（登录后顶部导航切换）；接口见 [API 契约](design/API_CONTRACT.md)。管理员创建初始账号后，首次登录需要改密才能使用业务接口（阶段 3 既有行为）。

## 课程 Agent 与 RAG（app v11）

- **注册与登录**：学生 / 教师在登录页切换到「注册」自行建号（账号 3–32 位字母/数字/`_ . -`，密码至少 8 位且满足三类字符）；管理员初始化与首登改密流程保留。
- **课程 Agent**：原「工作区」在界面上称为 Agent；可在「当前 Agent」下拉中新建 / 配置，选择官方课程、我的自定义课程或课表识别出的课程，并补充个人资料。
- **我的课程库**：自定义课程内容会自动切片并参与 Agent 检索；自定义课程仅本人可见，删除后自动从相关 Agent 移出。
- **课表智能导入**：支持课表图片（本地 RapidOCR 离线识别并重建表格，配置 `extra.vision=true` 的视觉模型时优先识图）、Excel（xlsx）、CSV / TXT / MD / JSON 与粘贴文本；导入先返回预览，确认后批量写入。依赖 `python-multipart`、`openpyxl`、`pillow`、`rapidocr-onnxruntime` 已列入 `requirements.txt`。
- **校历与作息**：在「我的课表 → 校历与作息」配置第一周开始日期、学期总周数、周次校准偏移，以及每天节数、第一节课时间、每节课时长、课间、午休位置与时长；系统自动生成每节课起止时间。设置后课表查询按当前周次过滤单双周/起止周并补齐上下课时间；未设置时提供明确提示。相关数据保存在 `academic_terms` 与 `bell_schedules`（app v6）。
- **新手导览**：首次登录自动弹出 11 步高亮导览，可跳过此步或跳过教学；完成状态写入 `account_profiles.tour_completed_version`（app v7），之后不再自动弹出；侧栏「新手指引」可随时重看。
- **平台默认检索模型**：运维后台「模型与用量」可配置平台默认向量（预置硅基流动 `BAAI/bge-m3`）与重排（`BAAI/bge-reranker-v2-m3`）模型，API Key 加密入库、仅显示掩码；未配置个人同类型模型的用户自动使用平台默认，配置个人服务后优先个人配置。对话模型仍由用户自行接入。
- **教师自助开课**：教师账号在「教师工作台」自助开课并生成邀请码、上传并发布资料；学生凭邀请码加入或直接加入公开课；**课程内容（资料、作业、课程 Agent 检索）一律要求加入课程后才能访问**（公开课仅表示无需邀请码即可直接加入）；相关数据在 `courses.invite_code` 与 `platform_providers`（app v8）。
- **资料缺口与课程自测**（app v9）：拒答可反馈给任课老师并在教师工作台处理（`question_gaps`）；基于 Agent 课程资料生成带出处的自测题、服务端判分与错题本（`quizzes` / `quiz_attempts`）；自测生成需要用户已接入对话模型（平台的免费向量/重排默认模型负责检索）。
- **教学闭环（app v11）**：教师端每门所授课程自动创建一个课程 Agent（不可跨课程组合）；教师工作台上传课件文件（≤50MB，支持 PDF / Word / PPT / Excel / 文本 / 音视频，解析文本进入检索，原始文件存 `document_files` 供学生在线预览与下载）；教师在课程 Agent 中用自然语言出作业（草稿 → 发布并通知学生）、批改并生成讲解报告、生成课堂 PPT 讲稿（导出 `.pptx` / Markdown）；学生端「课程作业」作答时可边做边问 Agent，提问被记录为 Agent 使用情况。相关表：`document_files`、`assignments`、`assignment_attempts`、`assignment_agent_logs`、`notifications`、`lecture_decks`。
- **模型要求**：教师的出题/批改/讲稿工具需要教师账号已配置对话模型与向量模型；学生作业内“问 Agent”需要学生已配置对话模型（向量/重排可用平台默认）；平台默认仍只覆盖 embedding / rerank。
- **备份提示**：课件原文件与讲稿 `.pptx` 存放在 SQLite（`document_files` / `lecture_decks`），备份 `var/app.db` 时会一并备份，库体积会随课件增长；大量课件场景建议后续迁移对象存储。
- **主页对话附件**（app v10）：聊天输入框支持上传 PDF / Word(.docx) / PPT(.pptx) / Excel(.xlsx) / TXT / MD / CSV 与 MP3 / WAV / M4A / MP4 等音视频（单文件 ≤50MB，单会话最多 12 个），解析或本地语音转写后切片为会话级临时资料，参与混合检索并带「对话附件」引用回答；数据存 `conversation_attachments` / `attachment_chunks`。依赖 `python-docx`、`pypdf`、`python-pptx`、`faster-whisper`、`av>=12,<14`（PyAV 14+ 与 faster-whisper 不兼容）。音视频首次使用需下载 whisper 模型（默认 `small` ≈460MB，中文识别准确度明显优于 tiny；资源受限可设 `SMART_SYSTEM_ASR_MODEL=tiny`≈75MB；模型缓存 `var/models/whisper`，`SMART_SYSTEM_ASR_MODEL_DIR` 可改目录；未设置 `HF_ENDPOINT` 时自动使用 `https://hf-mirror.com`）；离线部署请提前在有网机器上下载并拷贝 `var/models/whisper`。旧版 `.doc/.ppt/.xls` 需另存为 `.docx/.pptx/.xlsx`。
- **管理员运维后台**：`admin` 账号登录后直接进入独立运维后台（概览 / 账号管理 / 知识库运维 / 模型与用量 / 系统状态 / 审计日志），不进入学习聊天界面；其余账号（学生 / 教师）界面不变。公开注册只开放学生 / 教师角色，管理员由 `python run.py init-admin` 初始化或由后台创建。模型接口地址在后台脱敏展示，API Key 始终不返回。
- **模型服务**：登录后在「模型服务设置」中按类型（对话 / 向量 / 重排）添加服务商，支持连接测试与默认切换；API Key 使用 `SMART_SYSTEM_SECRET_KEY` 加密存入 SQLite，接口仅返回掩码。
- **向量存储**：默认使用 Qdrant 本地嵌入模式（`SMART_SYSTEM_QDRANT_PATH`，默认 `var/qdrant`，同一时间只允许一个进程访问）；生产建议部署独立 Qdrant 服务并设置 `SMART_SYSTEM_QDRANT_URL` 与 `SMART_SYSTEM_QDRANT_API_KEY`。
- **前端**：React 产物位于 `src/smart_system/app/web/spa/`，由 `/` 直接托管；重新构建执行 `cd frontend && npm install && npm run build`。
- **SQLite 上线**：单实例部署可直接使用；开启 WAL，定期运行 `scripts/backup.py` 备份，并将 `var/` 与 Qdrant 数据目录挂持久化磁盘。多实例或高并发写入时再迁移 PostgreSQL。
- **生产环境**：必须设置 `SMART_SYSTEM_ENV=production`、`SMART_SYSTEM_COOKIE_SECURE=true`、`SMART_SYSTEM_SECRET_KEY`（随机长字符串），并在 HTTPS 反向代理后运行。
- **演示数据**：`seed_demo.py` 创建的演示账号（`demo-teacher` / `demo-student` / `demo-student-2`，密码 `Passw0rd!`）登录后需各自在设置页配置模型服务；也可由管理员先配置。

## 检查、清理和备份

```bash
python run.py doctor
python scripts/backup.py --out backup
python scripts/backup.py --restore backup/app-YYYYMMDD-HHMMSS-ffffff.db --to var/restore-check.db
python run.py --db var/restore-check.db doctor
python -X utf8 scripts/verify_release.py
```

资料默认留存 180 天（`retention_until` 字段）；到期后由管理员调用 `POST /api/documents/purge` 清理（删除资料、切片及其引用，并写审计）。恢复时使用备份命令输出的实际文件名，并选择隔离路径作为恢复目标。初始化凭据、`.env`、数据库和备份均为本地文件。对外部署需启用 HTTPS、`SMART_SYSTEM_ENV=production` 与 `SMART_SYSTEM_COOKIE_SECURE=true`，在接入真实业务资料前确认授权与留存周期。
