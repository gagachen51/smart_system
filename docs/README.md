# smart_system 文档索引

新成员从[对接文档](HANDOFF.md)开始。安装和启动见[项目首页](../README.md)，工作阶段和提交要求见[工程工作流](WORKFLOW.md)。

| 阶段 | 文档 |
|---|---|
| 0 立项 | [项目启动单](PROJECT_KICKOFF.md) |
| 1 需求 | [需求规格](requirements/SRS.md)、[需求验证](requirements/REQ_VALIDATION.md)、[AI 使用记录](verification/AI_USAGE_VERIFICATION.md) |
| 2 设计 | [系统设计](design/SDD.md)、[接口契约](design/API_CONTRACT.md)、[数据存储与 13 张表](design/DATA_MODEL.md)、[架构决策](design/adr/ADR-001-stage3-foundation.md)、[阶段 4 架构决策](design/adr/ADR-002-course-content-and-qa.md)、[测试计划](verification/TEST_PLAN.md) |
| 3 骨架 | [测试报告](verification/TEST_REPORT.md)、[部署与运维](DEPLOY_AND_OPS.md) |
| 4 核心编码 | 账号与课程管理、课程资料、检索问答、课程资料/检索问答视图（见 SRS FR-04~FR-06、API 契约与测试报告阶段 4 节）；逐项交付说明见[阶段 4 交付说明](STAGE4_DELIVERY.md) |

当前实现以代码和实测为准，需求范围以 SRS 为准。修改已冻结的需求时，同步更新设计、接口契约和测试。历史记录按对应版本解读。通用模板和初始流程可从阶段 3 提交查阅。 [原版工作流和文档模板](https://github.com/gagachen51/smart_system/tree/9cdb6b6af09a11b54ca00a0ed34220e9b42e3521/docs)
