# smart_system

面向课程学习的智能问答与知识检索系统。当前版本交付阶段 0–3 的文档和运行骨架。学生可查看已选及公开课程，教师可查看所授课程，系统管理员可查看全部课程。

## 本地运行

需要 Python 3.11+。运行前端测试需要 Node.js 22+。以下命令使用已激活的 Python 虚拟环境。

```bash
python -m pip install -r requirements.txt
python run.py init-db
python run.py init-admin
python run.py doctor
python run.py serve --port 8010
```

访问 `http://127.0.0.1:8010/`。初始管理员凭据写入 `initial_admin_credentials.txt`，首次登录后需改密并重新登录。需要演示课程时，按[部署与运维](docs/DEPLOY_AND_OPS.md)运行 `scripts/seed_demo.py`。

```bash
python -m pytest -q
node --test tests/frontend.test.cjs
python -X utf8 scripts/verify_release.py
```

## 项目导航

- [成员对接](docs/HANDOFF.md)与[项目文档索引](docs/README.md)
- `src/smart_system/` 包含业务应用和通用内核。
- `scripts/` 包含启动、演示数据、备份和发布自检脚本。
- `tests/` 包含后端和前端测试。
