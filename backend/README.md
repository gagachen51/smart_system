# Backend（FastAPI + SQLAlchemy + Chroma）

## 快速开始

```bash
# 1) 安装依赖（建议虚拟环境）
python -m pip install -r backend/requirements.txt

# 2) 一键建库 + 种子（D1 并行解耦契约）
python backend/scripts/seed.py

# 3) 启动 FastAPI
python -m uvicorn app.main:app --reload --app-dir backend
# 打开 http://127.0.0.1:8000/docs
```

## 种子结果

`seed.py` 会重建 `data/app.db` 与 `data/chroma/`，写入：

- 2 门课程：C001 软件工程、C002 数据结构
- 7 个账号：1 管理员、2 教师、4 学生
- 7 份资料：published / pending_review / process_failed / offline
- 22 个切片：D-01(7)、D-02(4)、D-03(2)、D-05(1)、D-06(3)、D-11(5)
- 2 条 FAQ
- 11 项系统参数
- 22 条 Chroma 向量（确定性占位向量，真实链路替换为 Embedding API）

演示密码：`Passw0rd!`（所有种子账号）。

## 目录

```
backend/
├─ app/
│  ├─ main.py            # FastAPI 入口 + /api/v1/health
│  ├─ db.py              # SQLite WAL/busy_timeout + Session
│  ├─ core/config.py     # 环境配置
│  ├─ domain/constants.py# 状态/参数默认值
│  ├─ models/            # 11 张核心表 ORM
│  ├─ schemas/dto.py     # ChunkDTO/SearchHitDTO/ErrorEnvelope
│  ├─ api/               # 路由（Sprint 1 逐步扩展）
│  ├─ services/          # 领域服务（待实现）
│  ├─ repositories/      # 查询/事务（待实现）
│  └─ integrations/      # LLM/Chroma/BM25/解析器（待实现）
├─ scripts/seed.py
├─ tests/
└─ requirements.txt
```

## 已有约束

- SQLite 连接强制 `journal_mode=WAL`、`busy_timeout=5000`、`foreign_keys=ON`；
- 单 JWT 24h，不做 refresh token 表；
- 解析/向量化用 FastAPI `BackgroundTasks`，不建独立 job 表；
- 通知走 `NotificationPort` 空适配器，P0 不建 `notifications` 表。
