# smart_system 文档索引

新成员从[对接文档](HANDOFF.md)开始。安装和启动见[项目首页](../README.md)，工作阶段和提交要求见[工程工作流](WORKFLOW.md)。

## 当前版本交付文档（app v11）

| 文档 | 内容 |
|---|---|
| [系统说明文档](SYSTEM_GUIDE.md) | **现行口径**：基于当前代码与实测的架构、模块、数据、接口、安全、测试与已知限制 |
| [操作与运维手册](USER_MANUAL.md) | **现行口径**：部署启动、管理员/教师/学生分角色操作与排错 FAQ |
| [系统架构设计报告](../系统架构设计报告.md) | 面向最终交付的系统架构设计报告：上下文、分层架构、模块与引擎组合、RAG / 附件 / 课表 / 自测等关键流程、数据模型（app v11）、接口、安全、部署与设计取舍 |
| [测试报告](../测试报告.md) | 面向最终交付的测试报告：测试环境与策略、102 项 pytest / 8 项 Node / 64 项原型 / 发布自检 / CI / 浏览器端到端实测结果、需求覆盖矩阵、缺陷记录与遗留问题 |
| [Agent 工作区与 RAG 架构](design/AGENT_RAG_ARCHITECTURE.md) | 逐项能力说明、数据模型与 API 列表、开源调研与许可证说明 |
| [部署与运维](DEPLOY_AND_OPS.md) | 本地启动、环境变量、备份恢复、生产加固与依赖说明 |

> 下方阶段 0–4 的文档为**历史基线**（对应 app v1–v2 与经典脚本前端），保留作追溯；当前实现以代码与上述交付文档为准。

| 阶段（0–4 为历史基线，5 为当前版本） | 文档 |
|---|---|
| 0 立项 | [项目启动单](PROJECT_KICKOFF.md) |
| 1 需求 | [需求规格](requirements/SRS.md)、[需求验证](requirements/REQ_VALIDATION.md)、[AI 使用记录](verification/AI_USAGE_VERIFICATION.md) |
| 2 设计 | [系统设计](design/SDD.md)、[接口契约](design/API_CONTRACT.md)、[架构决策](design/adr/ADR-001-stage3-foundation.md)、[阶段 4 架构决策](design/adr/ADR-002-course-content-and-qa.md)、[测试计划](verification/TEST_PLAN.md) |
| 3 骨架 | [测试报告](verification/TEST_REPORT.md)、[部署与运维](DEPLOY_AND_OPS.md) |
| 4 核心编码 | 账号与课程管理、课程资料、检索问答、课程资料/检索问答视图（见 SRS FR-04~FR-06、API 契约与测试报告阶段 4 节）；逐项交付说明见[阶段 4 交付说明](STAGE4_DELIVERY.md) |
| 5 课程 Agent 改版（app v11） | [课程 Agent 与 RAG 架构](design/AGENT_RAG_ARCHITECTURE.md)：教师端一门课一个课程 Agent、课件文件上传与学生预览下载、AI 作业闭环（出题→发布通知→作答边做边问 Agent→批改与讲解报告）、课堂 PPT 讲稿生成导出；注册登录、首次使用新手导览、管理员运维后台（概览/账号处置/知识库切片与向量覆盖/平台默认模型/模型接入统计/系统状态/审计日志）、平台默认免费向量与重排模型、教师自助开课与学生邀请码加入、资料缺口反馈闭环、基于课程资料的自测与错题本、主页对话附件上传（Word/PDF/PPT/Excel/音视频转写）与附件问答引用、课程 Agent、我的课程库与自定义课程、课表识图/Excel/文本智能导入、校历与作息、周次感知课表问答、模型设置中心、Qdrant 混合检索、SSE 对话、开源调研与许可证说明 |

当前实现以代码和实测为准，需求范围以 SRS 为准。修改已冻结的需求时，同步更新设计、接口契约和测试。历史记录按对应版本解读。通用模板和初始流程可从阶段 3 提交查阅。 [原版工作流和文档模板](https://github.com/gagachen51/smart_system/tree/9cdb6b6af09a11b54ca00a0ed34220e9b42e3521/docs)
