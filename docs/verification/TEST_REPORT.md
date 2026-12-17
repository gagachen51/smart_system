# 阶段 0–3 测试报告

2026-12-17，Windows，Python 3.12.14，Node.js 24.21.0。所有初始化和写入操作使用隔离的临时库。

| 阶段 | 检查或命令 | 实测结果 |
|---|---|---|
| 0 | `git ls-remote --symref`、`git show`、模板 `python -X utf8 scripts/verify_release.py` | 核对原仓库默认分支与项目资料，模板发布自检通过。 |
| 1 | 原仓库隔离副本 `node --test "prototype/tests/*.cjs"`，对照 SRS 与 A.2 台账 | 原型 64 项通过，课程可见性场景形成当期走查记录。 |
| 2 | 对照 SRS、SDD、API 契约和测试计划；`python -m pytest -q tests/test_architecture.py` | 规则落点明确，4 项架构测试通过。 |
| 3 | `python scripts/init_project.py <target> --name "Smart System" --package smart_system --env-prefix SMART_SYSTEM` | 生成 `src/smart_system`，项目元数据及环境变量前缀一致。 |
| 3 | `python -X utf8 scripts/verify_release.py` | `RESULT=PASSED`，pytest 33 项通过，Node 3 项通过，开发库未改动。 |
| 3 | 临时库 `init-db` 两次、`init-admin` 两次、`doctor`、演示种子两次、`serve` 和实际 HTTP 请求 | 第二次迁移 `APPLIED=[]`，管理员仅创建一次，诊断通过。页面、4 个静态资源及 OpenAPI 可访问。匿名 401，首登改密前 403，改密后可取两门课程，登出后 401。 |

阶段 3 的备份用例初次运行发现测试夹具未生成预期审计数据。调整为显式写入审计记录并验证恢复结果后，全量自检通过。HTTP 烟测脚本首次未过滤凭据文件说明行导致读取失败，调整过滤后烟测通过。

当前 FastAPI/Starlette 测试客户端使用 `httpx` 时报告一条依赖弃用警告，33 项测试均通过。基线发布自检在 Windows 使用 `-X utf8` 避免 Node 输出的 Unicode 标记受 GBK 终端影响。当前范围为本地单进程骨架，问答、语料处理和外部集成留待后续验证。
