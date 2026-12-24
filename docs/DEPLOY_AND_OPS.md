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

脚本插入带 `DEMO-` 前缀的 5 门课程（`DEMO-CS102` 数据库原理、`DEMO-SE101` 软件工程、`DEMO-DS201` 数据结构、`DEMO-OS301` 操作系统、`DEMO-NET401` 计算机网络；其中 `DEMO-SE101`、`DEMO-OS301` 为公开课，其余为选课可见；每门课带上课时间，如 `周一 1-2 节`，已有课程若上课时间为空也会补填）、3 个演示账号（`demo-teacher`、`demo-student`、`demo-student-2`，密码 `Passw0rd!`）、8 条成员关系（`demo-teacher` 为 5 门课的授课教师；`demo-student` 选了 `DEMO-CS102`、`DEMO-DS201`；`demo-student-2` 选了 `DEMO-NET401`）、13 份示例资料（8 份已发布、5 份待审核）与 33 个切片；可重复执行，第二次运行时资料与切片新增数为 0。登录 `demo-teacher` 可在“课程资料”页审核/上传，登录 `demo-student` 可在“检索问答”页检索与提问。

阶段 4 的页面为“课程列表 / 课程资料 / 检索问答”三个视图（登录后顶部导航切换）；接口见 [API 契约](design/API_CONTRACT.md)。管理员创建初始账号后，首次登录需要改密才能使用业务接口（阶段 3 既有行为）。

## 检查、清理和备份

```bash
python run.py doctor
python scripts/backup.py --out backup
python scripts/backup.py --restore backup/app-YYYYMMDD-HHMMSS-ffffff.db --to var/restore-check.db
python run.py --db var/restore-check.db doctor
python -X utf8 scripts/verify_release.py
```

资料默认留存 180 天（`retention_until` 字段）；到期后由管理员调用 `POST /api/documents/purge` 清理（删除资料、切片及其引用，并写审计）。恢复时使用备份命令输出的实际文件名，并选择隔离路径作为恢复目标。初始化凭据、`.env`、数据库和备份均为本地文件。对外部署需启用 HTTPS、`SMART_SYSTEM_ENV=production` 与 `SMART_SYSTEM_COOKIE_SECURE=true`，在接入真实业务资料前确认授权与留存周期。
