# E-CD-01 页面与逻辑接口一致性检查

> 证据编号：E-CD-01　｜　生成工具：`tools/check-ui-consistency.js`　｜　生成日期：2026-12-08　｜　检查对象：`prototype/index.html`、`prototype/app.js`、`prototype/domain.js`（与提交版本一致）
> 检查方法：静态扫描 app.js 引用的元素 id 与调用的 `KBSCore` API，逐项核对是否在 index.html / domain.js 中存在；data-act 取值与处理分支逐个对应。

## 1. 检查项汇总

| 检查项 | 数量 | 结果 |
|---|---|---|
| app.js 引用的元素 id（含动态白名单 23 个） | 77 | 缺失 0 个 |
| index.html 静态元素 id | 65 | 未被页面引用（仅提示） 7 个 |
| app.js 调用的 KBSCore API | 38 | 领域层缺失 0 个（domain.js 共导出 78 个 API） |
| 页面 data-act 取值 | 28 | 未处理 0 个 |

## 2. 明细

- **元素 id 缺失列表**（app.js 引用但页面不存在且不在动态白名单）：`[]`
- **未被引用的静态 id**（提示项，不算缺陷）：`[view-library, view-qa, rate-reason, view-mine, view-admin, view-quality, view-dashboard]`
- **API 缺失列表**（app.js 调用但 domain.js 未导出）：`[]`
- **未处理的 data-act**：`[]`

## 3. 结论

**通过**：页面引用的元素 id 与调用的领域 API 全部存在，data-act 取值均有对应处理分支，无缺失。

说明：动态弹窗元素（23 个 id）由 app.js 的 `modalFor()` 在运行时写入，故列入白名单核对其确有创建分支。
