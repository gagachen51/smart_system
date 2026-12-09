# Web 前端（Sprint 1 骨架）

> 基于 `prototype/` 的原生交互资产迁移重构，生产前端不引入 Vue/Vite/Webpack；`prototype/` 保留为需求验证证据。

## 运行

原生 ES Modules 需要 HTTP 环境（`file://` 会被浏览器 CORS 限制），请用静态服务器：

```bash
# 在项目根目录
python -m http.server 8080 --directory web
```

打开：

- Mock 模式（无需后端）：<http://127.0.0.1:8080/?mock=1>
- 真实接口模式（FastAPI 已启动）：<http://127.0.0.1:8080/>

## 目录

```
web/
├─ index.html
├─ css/style.css
└─ js/
   ├─ api.js        # fetch + JWT + 错误码
   ├─ sse.js        # POST SSE（fetch + ReadableStream）与 Mock 流
   ├─ store.js      # 轻量状态
   └─ app.js        # 登录/检索/问答/引用卡片
```

## D1~D2 并行约定

- 陈高阳先用 `?mock=1` 与 `mockQaStream()` 完成 SSE 打字机、参考来源卡片与错误态；
- 后端 `/api/v1` 就绪后，去掉 `?mock=1` 即切换真实接口；
- 事件协议固定：`references` → `delta` → `done`，异常 `error`。

## 待接入

- `/auth/login`、`/courses/{id}/search`、`/courses/{id}/qa/stream`；
- 资料管理、纠错、FAQ、看板页面在 Sprint 2 按 `docs/api/openapi.yaml` 扩展。
