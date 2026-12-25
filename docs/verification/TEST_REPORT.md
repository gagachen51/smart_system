# 测试报告（阶段 0–4）

> 说明：本文记录阶段 0–4 的历史测试结果。当前版本为 **app v11**（React SPA、Qdrant 混合检索、对话附件与音视频转写、教师课程 Agent、AI 作业闭环与 PPT 讲稿），完整测试报告见根目录 [测试报告](../../测试报告.md)。
>
> 轻量加固与文档同步分支（`fix/light-hardening-and-docs`）实测更新：`python -X utf8 -m compileall -q src scripts tests` 通过；`python -X utf8 -m pytest -q` **120 passed in 95.92s**（原 102 项 + 取消同名覆盖新增 2 项 + 新增 `tests/test_light_hardening.py` 16 项）；`node --test tests/*.cjs` **8/8**、`node --test prototype/tests/*.cjs` **64/64**；`python -X utf8 scripts/verify_release.py` **RESULT=PASSED**（`DEV_DB_UNTOUCHED=true`）。

## 阶段 0–3（2026-12-17，原交付记录，未增改）

Windows，Python 3.12.14，Node.js 24.21.0。所有初始化和写入操作使用隔离的临时库。

| 阶段 | 检查或命令 | 实测结果 |
|---|---|---|
| 0 | `git ls-remote --symref`、`git show`、模板 `python -X utf8 scripts/verify_release.py` | 核对原仓库默认分支与项目资料，模板发布自检通过。 |
| 1 | 原仓库隔离副本 `node --test "prototype/tests/*.cjs"`，对照 SRS 与 A.2 台账 | 原型 64 项通过，课程可见性场景形成当期走查记录。 |
| 2 | 对照 SRS、SDD、API 契约和测试计划；`python -m pytest -q tests/test_architecture.py` | 规则落点明确，4 项架构测试通过。 |
| 3 | `python scripts/init_project.py <target> --name "Smart System" --package smart_system --env-prefix SMART_SYSTEM` | 生成 `src/smart_system`，项目元数据及环境变量前缀一致。 |
| 3 | `python -X utf8 scripts/verify_release.py` | `RESULT=PASSED`，pytest 33 项通过，Node 3 项通过，开发库未改动。 |
| 3 | 临时库 `init-db` 两次、`init-admin` 两次、`doctor`、演示种子两次、`serve` 和实际 HTTP 请求 | 第二次迁移 `APPLIED=[]`，管理员仅创建一次，诊断通过。页面、4 个静态资源及 OpenAPI 可访问。匿名 401，首登改密前 403，改密后可取两门课程，登出后 401。 |

阶段 3 的备份用例初次运行发现测试夹具未生成预期审计数据。调整为显式写入审计记录并验证恢复结果后，全量自检通过。HTTP 烟测脚本首次未过滤凭据文件说明行导致读取失败，调整过滤后烟测通过。

## 阶段 4（2026-12-17，本次交付）

Windows，Python 3.12.13，Node.js 24.21.0。所有初始化和写入操作使用隔离的临时库。

| 阶段 | 检查或命令 | 实测结果 |
|---|---|---|
| 4 | `python -m pytest -q` | **59 passed**, 1 warning in 34.65s（基线 33 + 新增 26：`test_content_rules.py` 8、`test_management_api.py` 6、`test_documents_api.py` 5、`test_qa_api.py` 6、`test_seed_demo.py` 1）。 |
| 4 | `node --test --test-isolation=none tests/frontend.test.cjs tests/frontend_content.test.cjs` | **8 passed**, 0 failed（基线 3 + 新增 5）。当前沙箱限制 Node 测试子进程（默认 `node --test` 报 `spawn EPERM`），改用同进程 `--test-isolation=none`；常规机器直接用 `node --test tests/frontend.test.cjs tests/frontend_content.test.cjs`。 |
| 4 | `python -X utf8 scripts/verify_release.py --allow-missing-node`（从 PATH 移除 Node，Node 步骤跳过） | `RESULT=PASSED_WITH_SKIPPED`：`init-db` 两次幂等、`init-admin`、`doctor`、备份/恢复演练、`pytest` 59 项、`DEV_DB_UNTOUCHED=true`、`WORKDIR_REMOVED=true`。Node 测试因沙箱无法 spawn 未在该脚本内执行，已单独执行并通过 8 项。 |
| 4 | 临时库 `init-db`（`APPLIED=[["core",1],["app",1],["app",2]]`）、`init-admin`、`seed_demo.py` 两次 | 首次 `DEMO_COURSES_READY=true`、`DEMO_ACCOUNTS_READY=3`、`DEMO_DOCUMENTS_READY=3`、`DEMO_CHUNKS_READY=6`；第二次 `DEMO_DOCUMENTS_READY=0`、`DEMO_CHUNKS_READY=0`（幂等）。 |
| 4 | 临时库启动服务（`run.py serve --port 8020`）并做 HTTP 烟测（`SMOKE_OK=true`） | 主页含 `documents.js`、`qa.js` 与导航节点，4 个静态资源 200；管理员首登改密后：创建账号/课程/名册导入；教师上传→审核通过；学生仅见已发布资料、检索命中、问答带 2 条引用、拒答无引用、历史 1 条；`/openapi.json` 共 18 条路径。 |
| 4 | 既有回归核对 | `tests/test_architecture.py` 4 项通过；`tests/test_auth_api.py`、`tests/test_courses_api.py`、`tests/test_core.py`、`tests/test_backup.py`、`tests/test_init_project.py` 全部通过；`tests/test_migrations_audit.py` 仅把 `app` 期望版本由 1 更新为 2（阶段 4 新增 `app` v2 迁移，符合“已应用迁移只追加版本”）。 |

### 阶段 4 基线对比

| 项目 | 阶段 3 基线 | 阶段 4 交付 | 结论 |
|---|---:|---:|---|
| pytest | 33 passed | 59 passed | 新增 26 项，无回归 |
| Node 前端测试 | 3 passed | 8 passed | 新增 5 项，无回归 |
| 数据库迁移版本 | `core 1 / app 1` | `core 1 / app 1, app 2` | 只追加，不改 v1 |
| OpenAPI 路径 | 2 | 18 | 仅新增阶段 4 路径 |

### 阶段 4 开发过程记录的问题与处理（如实记录）

1. 迁移测试原先断言 `schema_versions == {"core": 1, "app": 1}`；新增 `app` v2 后按“只追加版本”更新为 `app: 2`，并在断言中显式检查 `("app", 2) in first`。
2. 管理接口越权测试首次请求了不存在的课程 `/api/courses/1/...`，得到 404 而非 403；测试改为先创建课程再验证权限（找不到对象返回 404 是预期行为）。
3. 审计表主键是随机文本 id，按 `ORDER BY id` 排序不稳定；测试改为 `ORDER BY rowid`（审计表写入顺序即追加顺序）。
4. 课程资料测试在切换账号后未重新登录导致 CSRF 头与 Cookie 不匹配（403 `CSRF_FAILED`）；测试改为切换账号后重新登录再发请求。
5. HTTP 烟测首次在管理员强制改密前调用业务接口被 403 `PASSWORD_CHANGE_REQUIRED` 拦下（预期行为）；烟测脚本改为先改密、重新登录后再走业务链路。
6. 资料状态 `process_failed` 依赖“空白正文”路径；正常文本校验仍拒绝空字符串（BR-14），空白字符串按业务允许入库但切分失败，保证状态机可验证。

当前范围为本地单进程应用：资料处理为同步切分，检索与生成是本地确定性实现，未接入真实 Embedding/LLM 与二进制文件解析（见 ADR-002 的“未决”项）。
