# smart_system 文档索引

新成员从[对接文档](HANDOFF.md)开始。安装和启动见[项目首页](../README.md)，工作阶段和提交要求见[工程工作流](WORKFLOW.md)。

| 阶段 | 文档 |
|---|---|
| 0 立项 | [项目启动单](PROJECT_KICKOFF.md) |
| 1 需求 | [需求规格](requirements/SRS.md)、[需求验证](requirements/REQ_VALIDATION.md)、[AI 使用记录](verification/AI_USAGE_VERIFICATION.md) |
| 2 设计 | [系统设计](design/SDD.md)、[接口契约](design/API_CONTRACT.md)、[架构决策](design/adr/ADR-001-stage3-foundation.md)、[阶段 4 架构决策](design/adr/ADR-002-course-content-and-qa.md)、[测试计划](verification/TEST_PLAN.md) |
| 3 骨架 | [测试报告](verification/TEST_REPORT.md)、[部署与运维](DEPLOY_AND_OPS.md) |
| 4 核心编码 | 账号与课程管理、课程资料、检索问答、课程资料/检索问答视图（见 SRS FR-04~FR-06、API 契约与测试报告阶段 4 节）；逐项交付说明见[阶段 4 交付说明](STAGE4_DELIVERY.md) |
| 5 课程 Agent 改版（app v10） | [课程 Agent 与 RAG 架构](design/AGENT_RAG_ARCHITECTURE.md)：注册登录、首次使用新手导览、管理员运维后台（概览/账号处置/知识库切片与向量覆盖/平台默认模型/模型接入统计/系统状态/审计日志）、平台默认免费向量与重排模型、教师自助开课与学生邀请码加入、资料缺口反馈闭环、基于课程资料的自测与错题本、主页对话附件上传（Word/PDF/PPT/Excel/音视频转写）与附件问答引用、课程 Agent、我的课程库与自定义课程、课表识图/Excel/文本智能导入、校历与作息、周次感知课表问答、模型设置中心、Qdrant 混合检索、SSE 对话、开源调研与许可证说明 |

当前实现以代码和实测为准，需求范围以 SRS 为准。修改已冻结的需求时，同步更新设计、接口契约和测试。历史记录按对应版本解读。通用模板和初始流程可从阶段 3 提交查阅。 [原版工作流和文档模板](https://github.com/gagachen51/smart_system/tree/9cdb6b6af09a11b54ca00a0ed34220e9b42e3521/docs)
