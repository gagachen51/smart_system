# 部署与运维手册

> 版本：v0.1　适用版本：v0.1　更新日期：YYYY-MM-DD

## 1. 部署前提

- 操作系统：Windows、macOS 或 Linux；
- Python：3.11 或更高版本，推荐使用项目内 `.venv` 虚拟环境；
- 其他：可用磁盘空间、网络与端口权限、运行用户对数据库目录的写权限、准确的系统时间。

列出本项目的具体版本要求、磁盘、网络、权限与系统时间同步要求。

## 2. 配置

### 2.1 环境变量

| 变量 | 必填 | 默认值 | 生产要求 | 说明 |
|---|---|---|---|---|
| `APP_ENV` | 是 | `development` | `production` | 运行环境 |
| `APP_DB_PATH` | 否 | `var/app.db` | 本地磁盘路径 | 数据库位置 |
| `APP_COOKIE_SECURE` | 是 | `false` | `true` | 全站 HTTPS |
| `APP_CREDENTIALS_PATH` | 否 | `initial_admin_credentials.txt` | 受权限保护 | 一次性凭据文件 |

### 2.2 生产配置检查

- 生产环境必须开启安全 Cookie；
- 生产环境禁止演示模式；
- 反向代理后再按需开启代理头信任；
- 配置非法时进程应拒绝启动，不能静默回退。

## 3. 环境准备与初始化

### Windows（PowerShell）

```powershell
py -3 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe run.py init-db
.\.venv\Scripts\python.exe run.py init-admin
.\.venv\Scripts\python.exe run.py doctor
```

### macOS / Linux（Bash）

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python run.py init-db
python run.py init-admin
python run.py doctor
```

`init-admin` 只在无账号时创建首个管理员，生成一次性随机凭据并写入文件。首次登录后必须修改密码。凭据文件不得提交到版本库，交付后应妥善保管或删除。

## 4. 启动与进程托管

### 直接启动

```bash
# Windows（PowerShell）
.\.venv\Scripts\python.exe run.py serve --host 127.0.0.1 --port 8010

# macOS / Linux
python run.py serve --host 127.0.0.1 --port 8010
```

### 启动脚本

- Windows：`.\start-web.ps1`（可选 `-PythonPath <path-to-python.exe>`、`-Port 8010`、`-Lan`）
- macOS / Linux：`./start-web.sh`（可用 `PORT=8010`，或在命令后追加 `run.py serve` 参数）

启动脚本按标准顺序探测可用的 Python >= 3.11 解释器，并实际执行版本校验；不可用或低版本候选会被跳过。若找不到可用解释器，脚本以非零状态退出并列出探测顺序。

生产环境使用系统服务管理器托管并配置自动重启；不要依赖手工终端会话。

## 5. 反向代理与 HTTPS

- 反向代理应转发完整路径，不只转发 `/api`；
- 开启 HTTPS 后设置安全 Cookie；
- 仅在可信代理后开启 `APP_TRUST_PROXY`；
- 设置 `APP_PUBLIC_BASE_URL` 以生成正确的对外地址。

## 6. 升级与回滚

1. 备份数据库；
2. 停止服务；
3. 替换代码；
4. 执行 `init-db`（迁移幂等）；
5. 运行 `doctor` 与发布自检；
6. 启动并做冒烟验证。

回滚前确认数据库迁移是否向后兼容；不兼容时按备份恢复流程处理。

## 7. 备份与恢复

### 7.1 在线备份

```bash
python scripts/backup.py --out backup
```

脚本使用 SQLite 在线备份接口并立即执行 `PRAGMA integrity_check`，失败时返回非零退出码。

### 7.2 恢复演练

```bash
python scripts/backup.py --restore backup/<file>.db --to var/restored.db
python run.py --db var/restored.db doctor
```

每次发布前至少完成一次“备份 → 模拟正式库丢失 → 恢复 → 完整性检查”的演练。

## 8. 监控与维护

- 健康检查与 `doctor`；
- 日志级别与 JSON 日志；
- 磁盘空间、数据库大小、备份文件数量；
- 调度器状态与最近一次任务摘要；
- 定期清理过期备份与归档数据。

## 9. 安全清单

- [ ] 生产环境 `APP_ENV=production`
- [ ] `APP_COOKIE_SECURE=true`
- [ ] 演示模式关闭
- [ ] 初始管理员已改密，凭据文件已妥善处理
- [ ] 数据库目录仅运行用户可读写
- [ ] 反向代理启用 HTTPS 且完整转发
- [ ] 备份可恢复并已完成演练
- [ ] 日志未记录密码、令牌等敏感字段

## 10. 常见问题

| 现象 | 可能原因 | 处理 |
|---|---|---|
| 启动报配置错误 | 生产环境未开启安全 Cookie 或开启了演示模式 | 修正配置后重启 |
| 健康检查失败 | 数据库不可写或文件被占用 | 检查权限、磁盘和锁 |
| 无法登录 | 会话过期、账号停用或密码错误 | 查看日志与账号状态 |
| 导出失败 | 超过行数上限 | 缩小筛选范围 |

## 11. 验收对照

列出部署、备份恢复、安全与已知限制的验收结果及证据。
