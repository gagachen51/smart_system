# 验证计划（阶段 0–4）

> 说明：本文为阶段 0–4 的验证计划基线。当前版本（app v10）的测试策略、执行结果与覆盖矩阵见根目录 [测试报告](../../测试报告.md)。

| 检查 | 执行方式 | 通过条件 |
|---|---|---|
| 需求与原型 | 核对 SRS 来源，并运行历史原型 Node 测试 | 原型场景可复现，阶段 3/4 范围与旧原型其余功能可区分。 |
| 纯规则与 API（阶段 3） | `python -m pytest -q tests/test_auth_api.py tests/test_courses_api.py tests/test_architecture.py` | 角色矩阵、缺失档案、空列表、首次改密、注销、课程存储及架构约束通过。 |
| 账号与名册（阶段 4） | `python -m pytest -q tests/test_management_api.py tests/test_seed_demo.py` | 管理员专属、教师仅本人课程、关系匹配角色、重复导入幂等、非法批次整批拒绝、账号与档案同事务与审计通过。 |
| 课程资料（阶段 4） | `python -m pytest -q tests/test_documents_api.py tests/test_content_rules.py` | 类型/大小/正文校验、状态机 ST-02、驳回/下架原因必填、未发布不可见、重试、留存清理与审计通过。 |
| 检索与问答（阶段 4） | `python -m pytest -q tests/test_qa_api.py tests/test_content_rules.py` | 只检索已发布切片、top_k 上限、覆盖率阈值拒答、引用快照与历史记录、越权拒绝通过。 |
| 全量后端 | `python -m pytest -q` | 全部通过（阶段 4 基线 59 项）。 |
| 前端 | `node --test tests/frontend.test.cjs tests/frontend_content.test.cjs` | 课程列表、文档视图转义与管理控件、问答视图表单、空态与会话 CSRF 请求构造通过（8 项）。 |
| 新环境与恢复 | `python -X utf8 scripts/verify_release.py` | 迁移、管理员、诊断、备份恢复及全部测试通过，开发库无写入。 |
| HTTP 烟测 | 临时库启动服务，请求主页、静态资源、登录、改密、课程/资料/检索/问答接口 | 页面和新脚本 200；账号创建、课程、名册、上传审核、检索问答与拒答全链路通过；`/openapi.json` 含新路径。 |

所有数据库测试使用临时目录。未通过或跳过项在[测试报告](TEST_REPORT.md)记录影响与退出条件。
