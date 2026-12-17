# Smart System · 课程知识检索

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

## 项目文档

- [成员对接文档](docs/HANDOFF.md)
- [项目启动单](PROJECT_KICKOFF.md)与[工作流](docs/WORKFLOW.md)
- [需求规格](docs/SRS.md)、[需求验证](docs/REQ_VALIDATION.md)、[AI 使用记录](docs/AI_USAGE_VERIFICATION.md)
- [系统设计](docs/SDD.md)、[API 契约](docs/API_CONTRACT.md)、[架构决策](docs/adr/ADR-001-stage3-foundation.md)
- [测试计划](docs/TEST_PLAN.md)、[测试报告](docs/TEST_REPORT.md)、[部署与运维](docs/DEPLOY_AND_OPS.md)

业务源码位于 `src/smart_system/app/`，通用内核位于 `src/smart_system/core/`。语料处理、检索和问答将在后续业务切片接入。
