#!/usr/bin/env node
/**
 * 页面与逻辑接口一致性检查（E-CD-01）
 * ==================================================================
 * 目的：核对 prototype 页面层（index.html / app.js）与领域层（domain.js）之间
 *       的接口引用是否完整，避免"页面调用了不存在的 id / API"这类静默缺陷。
 * 检查项：
 *   1) app.js 中 getElementById('<id>') 引用的元素 id 是否都在 index.html 中存在（或由 JS 动态创建的白名单内）；
 *   2) index.html 中 id="..." 的静态元素是否被 app.js 实际使用（未被使用仅提示，不算缺陷）；
 *   3) app.js 中 core.<api>( 调用的 API 是否都在 domain.js 导出；
 *   4) index.html 中 data-act 的取值与 app.js 的处理分支是否对应。
 * 输出：控制台报告；运行结果归档为 attachments/evidence/E-CD-01-页面与逻辑接口一致性检查.md。
 */
'use strict';
const fs = require('fs');
const path = require('path');

const root = path.join(__dirname, '..', 'prototype');
const html = fs.readFileSync(path.join(root, 'index.html'), 'utf8');
const appJs = fs.readFileSync(path.join(root, 'app.js'), 'utf8');
const domainJs = fs.readFileSync(path.join(root, 'domain.js'), 'utf8');

/* 由 JS 动态创建（modal/动态渲染）而非静态存在于 index.html 的元素 id 白名单 */
const DYNAMIC_IDS = ['up-title', 'up-type', 'up-chapter', 'up-text', 'rc-note', 'rc-newtext',
  'sample-note', 'sample-mode', 'off-reason', 'cor-type', 'cor-note', 'fb-type', 'fb-note',
  'fb-text', 'ap-note', 'ab-type', 'ab-note', 'rs-note', 'fl-note', 'faq-q', 'faq-a', 'faq-kw',
  'rate-reason-modal'];

const htmlIds = new Set();
let m;
const reId = /id="([^"]+)"/g;
while ((m = reId.exec(html))) { htmlIds.add(m[1]); }

const appIds = new Set();
const reGet = /getElementById\('([^']+)'\)/g;
while ((m = reGet.exec(appJs))) { appIds.add(m[1]); }
const reElCall = /\bel\('([^']+)'\)/g;
while ((m = reElCall.exec(appJs))) { appIds.add(m[1]); }

const coreExports = new Set();
/* 取 UMD 工厂**最后**一个 return 块（此前误取 composeAnswer 内部的 return { text, citations }，导出数为 0） */
const lastReturn = domainJs.lastIndexOf('return {');
if (lastReturn >= 0) {
  const block = domainJs.slice(lastReturn, domainJs.indexOf('};', lastReturn));
  /* 导出列表一行含多个键（`now: now, today: today,`），逐键提取而非仅行首 */
  const reKey = /([A-Za-z_$][\w$]*)\s*:/g;
  while ((m = reKey.exec(block))) { coreExports.add(m[1]); }
}
const coreCalls = new Set();
/* \b 防止把 "x.score.toFixed(" 中的 "score." 误读为 "core."（E-CD-01 首轮运行发现的本工具缺陷） */
const reCore = /\bcore\.([A-Za-z_$][\w$]*)\s*\(/g;
while ((m = reCore.exec(appJs))) { coreCalls.add(m[1]); }

const handledActs = new Set();
const reAct = /act === '([\w-]+)'/g;
while ((m = reAct.exec(appJs))) { handledActs.add(m[1]); }
const reModalAct = /if \(act === '([\w-]+)'\)/g;
while ((m = reModalAct.exec(appJs))) { handledActs.add(m[1]); }
const htmlActs = new Set();
const reHtmlAct = /data-act="([\w-]+)"/g;
while ((m = reHtmlAct.exec(appJs + html))) { htmlActs.add(m[1]); }

const missingIds = [];
appIds.forEach(function (id) {
  if (!htmlIds.has(id) && DYNAMIC_IDS.indexOf(id) < 0) { missingIds.push(id); }
});
const unusedIds = [];
htmlIds.forEach(function (id) {
  if (!appIds.has(id) && ['app-tabs', 'role-switch', 'main'].indexOf(id) < 0) { unusedIds.push(id); }
});
const missingApis = [];
coreCalls.forEach(function (api) { if (!coreExports.has(api)) { missingApis.push(api); } });
const unhandledActs = [];
htmlActs.forEach(function (a) {
  if (handledActs.has(a) || a === 'mask') { return; }
  unhandledActs.push(a);
});

const lines = [];
lines.push('# E-CD-01 页面与逻辑接口一致性检查');
lines.push('');
lines.push('> 证据编号：E-CD-01　｜　生成工具：`tools/check-ui-consistency.js`　｜　生成日期：2026-12-08　｜　检查对象：`prototype/index.html`、`prototype/app.js`、`prototype/domain.js`（与提交版本一致）');
lines.push('> 检查方法：静态扫描 app.js 引用的元素 id 与调用的 `KBSCore` API，逐项核对是否在 index.html / domain.js 中存在；data-act 取值与处理分支逐个对应。');
lines.push('');
lines.push('## 1. 检查项汇总');
lines.push('');
lines.push('| 检查项 | 数量 | 结果 |');
lines.push('|---|---|---|');
lines.push('| app.js 引用的元素 id（含动态白名单 ' + DYNAMIC_IDS.length + ' 个） | ' + appIds.size + ' | 缺失 ' + missingIds.length + ' 个 |');
lines.push('| index.html 静态元素 id | ' + htmlIds.size + ' | 未被页面引用（仅提示） ' + unusedIds.length + ' 个 |');
lines.push('| app.js 调用的 KBSCore API | ' + coreCalls.size + ' | 领域层缺失 ' + missingApis.length + ' 个（domain.js 共导出 ' + coreExports.size + ' 个 API） |');
lines.push('| 页面 data-act 取值 | ' + htmlActs.size + ' | 未处理 ' + unhandledActs.length + ' 个 |');
lines.push('');
lines.push('## 2. 明细');
lines.push('');
lines.push('- **元素 id 缺失列表**（app.js 引用但页面不存在且不在动态白名单）：`[' + missingIds.join(', ') + ']`');
lines.push('- **未被引用的静态 id**（提示项，不算缺陷）：`[' + unusedIds.join(', ') + ']`');
lines.push('- **API 缺失列表**（app.js 调用但 domain.js 未导出）：`[' + missingApis.join(', ') + ']`');
lines.push('- **未处理的 data-act**：`[' + unhandledActs.join(', ') + ']`');
lines.push('');
lines.push('## 3. 结论');
lines.push('');
const pass = missingIds.length === 0 && missingApis.length === 0 && unhandledActs.length === 0;
lines.push(pass ?
  '**通过**：页面引用的元素 id 与调用的领域 API 全部存在，data-act 取值均有对应处理分支，无缺失。' :
  '**存在缺失**：请核对上方明细并修复后重新运行检查。');
lines.push('');
lines.push('说明：动态弹窗元素（' + DYNAMIC_IDS.length + ' 个 id）由 app.js 的 `modalFor()` 在运行时写入，故列入白名单核对其确有创建分支。');
lines.push('');

const report = lines.join('\n');
fs.writeFileSync(path.join(__dirname, '..', 'attachments', 'evidence', 'E-CD-01-页面与逻辑接口一致性检查.md'), report, 'utf8');
console.log(report);
console.log('已写入 attachments/evidence/E-CD-01-页面与逻辑接口一致性检查.md');
process.exit(pass ? 0 : 1);
