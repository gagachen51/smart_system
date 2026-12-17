# smart_system 项目启动单

> 阶段 0 · 已确认执行方向 · 2026-12-17

## 项目与来源

- 小组 25，成员为陈景标、沈家炜、陈高阳、刘建修。
- 面向课程学习者提供按课程隔离的资料检索和有出处的问答。学生查找资料及出处，教师管理所授课程资料，系统管理员负责账号与运营配置。
- 既有 SRS v1.0（含 V-13）提供业务背景和课程权限规则。用户授权独立制定新基线并覆盖仓库当前文件，原概要设计与分工作为历史参考。 [旧仓库基线](https://github.com/gagachen51/smart_system/tree/b35699f58959a2e9e9a7b72ab5b087f1095f738d)

## 本次范围与验收

- 交付阶段 0–3 的文档和一个本机可运行的 Web 骨架。完整一期范围沿用既有 SRS 中的 P0 和 P1 核心项。
- 首个纵向切片为“登录后查看可见课程”。课程成员与公开范围沿用既有 SRS 的 `FR-02`、`BR-11` 和 `AC-05`。课程列表是后续检索的入口。
- 验收时使用隔离测试库检验全新环境连续两次 `init-db`、`init-admin`、`doctor` 和 HTTP 启动。测试覆盖学生已选或公开课程、教师所授课程、管理员课程访问以及匿名拒绝，页面可登录并展示后端返回的列表。
- 语料处理、混合检索、生成问答、纠错、报表与外部集成按既有需求留待后续阶段。信用分、申诉与多版本精确下架继续属于二期范围。
- 新基线直接发布到 `main`，以替换提交更新当前文件。Git 历史保留此前的需求、原型和证据。
- 里程碑按 `docs/WORKFLOW.md` 的立项、需求、设计、骨架顺序推进。既有团队指南记载两周的开发安排，本次阶段 0–3 未收到单独的交付日期。

## 工程决策

| 事项 | 决定 |
|---|---|
| 范围 | 本次交付阶段 0–3、课程列表切片及成员对接文档。 |
| 技术 | Python 3.11+、FastAPI、SQLite、内核 Cookie 会话、经典脚本、本机单进程。 |
| 标识 | 项目和 Python 包 `smart_system`，命令 `smart-system`，环境前缀 `SMART_SYSTEM`，角色 `student`、`teacher`、`admin`。 |
| 功能 | `auth` 和 `web` 开启，`scheduler` 和 `reporting` 关闭。 |

用户于 2026-12-17 授权按代理方案执行阶段 0–3 并直接覆盖目标仓库。阶段 1 严格采用已复核的课程访问规则，阶段 2 的工程取舍单独记录。后续业务尚待确认的问题列在 [SRS](requirements/SRS.md)。

## 阶段记录

- `git ls-remote --symref https://github.com/gagachen51/smart_system HEAD 'refs/heads/*'` 已核实目标默认分支为 `main`，四条功能分支和 `main` 均指向上述提交。
- `git show` 已核对目标仓库的 README、团队指南、SRS 与概要设计，确认已有可复用的需求和评审证据，且原概要设计与模板存在选型差异。
- 在目标仓库原型的隔离副本运行 `node --test "prototype/tests/*.cjs"`，64 项通过。这些是需求原型的测试结果。
- 在本地模板运行 `python -m pytest -q`，24 项通过，FastAPI 测试客户端报告 1 条 Starlette/httpx 兼容性弃用警告。`node --test "tests/*.test.cjs"` 的 3 项模板前端测试通过。
- 本地模板的 `python scripts/verify_release.py` 首次因 Windows GBK 终端无法输出 Node 的通过标记而退出。改用 `python -X utf8 scripts/verify_release.py` 后返回 `RESULT=PASSED`，第二次建库返回 `APPLIED=[]`，管理员初始化、诊断、备份恢复和回归测试均成功。
