# 阶段 3 部署与运维

## 本地环境

Python 3.11+，推荐使用虚拟环境。PowerShell 可用 `py -3 -m venv .venv` 创建，再执行 `.\.venv\Scripts\Activate.ps1` 激活。Bash 可执行 `python3 -m venv .venv` 和 `source .venv/bin/activate`。安装及启动见[项目首页](../README.md)。

环境配置采用 `SMART_SYSTEM_` 前缀，以 `.env.example` 为索引。服务默认绑定 `127.0.0.1:8010`，数据库默认位于 `var/app.db`。也可用 `python run.py --db <path> <command>` 指定隔离数据库。

快捷启动命令为 PowerShell 的 `.\scripts\start-web.ps1` 或 Bash 的 `./scripts/start-web.sh`。

## 演示课程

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

脚本只插入两条带 `DEMO-` 前缀的课程数据，可重复执行。管理员能够查看两门课程。学生和教师样例权限可用 `tests/test_courses_api.py` 的隔离数据复现。

## 检查和备份

```bash
python run.py doctor
python scripts/backup.py --out backup
python scripts/backup.py --restore backup/app-YYYYMMDD-HHMMSS-ffffff.db --to var/restore-check.db
python run.py --db var/restore-check.db doctor
python -X utf8 scripts/verify_release.py
```

恢复时使用备份命令输出的实际文件名，并选择隔离路径作为恢复目标。初始化凭据、`.env`、数据库和备份均为本地文件。对外部署需启用 HTTPS、`SMART_SYSTEM_ENV=production` 与 `SMART_SYSTEM_COOKIE_SECURE=true`，在接入真实业务资料前确认授权与留存周期。
