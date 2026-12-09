#!/usr/bin/env node
/**
 * Markdown → HTML 转换器（离线、零依赖），用于把本组报告打印成 PDF。
 *
 * 为什么需要它
 * ------------
 * 课程要求"主报告推荐使用 Markdown；使用 Word 时应同时提供 PDF"。本机未安装 pandoc / wkhtmltopdf
 * 且无可用 Python 运行时，因此提供这个零依赖 Node 脚本：把 Markdown 转成带打印样式的 HTML，
 * 再用 Edge/Chrome 无头模式 --print-to-pdf 导出 PDF（命令见本组《A 报告》A.1 节）。
 *
 * 用法（在项目根目录下执行）
 * --------------------------
 *   node tools/md2html.js                          # 转换根目录下三份主报告
 *   node tools/md2html.js 需求规格说明书.md         # 转换指定文件
 *   node tools/md2html.js attachments/*.md         # 通配符由 shell 展开
 *
 * 生成 `xxx.html`（与源文件同目录）后：
 *   "C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe" --headless --disable-gpu ^
 *     --no-pdf-header-footer --print-to-pdf=需求规格说明书.pdf "file:///.../需求规格说明书.html"
 *
 * 支持的语法：标题(#~######)、**粗体**、*斜体*、`行内代码`、代码块(```)、有序/无序列表、
 * 表格(| … |，含分隔行)、引用(>)、水平线(---)、链接([文本](地址))。
 * （与课程参考实现 tools/md2html.py 的语法覆盖一致，本组按 Node 运行时重写。）
 */
'use strict';
const fs = require('fs');
const path = require('path');

const CSS = `
@page { size: A4; margin: 16mm 14mm; }
* { box-sizing: border-box; }
body {
  font-family: "Microsoft YaHei", "PingFang SC", "Segoe UI", sans-serif;
  font-size: 10.5pt; line-height: 1.72; color: #16233a; margin: 0 auto; max-width: 900px; padding: 8px 6px 40px;
}
h1 { font-size: 19pt; border-bottom: 2px solid #2f5da8; padding-bottom: 6px; margin: 18px 0 12px; }
h2 { font-size: 15pt; border-left: 5px solid #2f5da8; padding-left: 8px; margin: 20px 0 10px; }
h3 { font-size: 12.5pt; color: #2f5da8; margin: 16px 0 8px; }
h4, h5, h6 { font-size: 11.5pt; margin: 14px 0 6px; }
p { margin: 7px 0; }
ul, ol { margin: 7px 0 7px 22px; padding: 0; }
li { margin: 3px 0; }
table { border-collapse: collapse; width: 100%; margin: 10px 0; font-size: 9.5pt; page-break-inside: auto; }
th, td { border: 1px solid #c8d4e8; padding: 5px 7px; text-align: left; vertical-align: top; word-break: break-word; }
th { background: #eef3fb; font-weight: 600; }
tr { page-break-inside: avoid; }
code { background: #f1f5fb; border-radius: 4px; padding: 1px 4px; font-family: Consolas, "Courier New", monospace; font-size: 9.5pt; }
pre { background: #f6f8fc; border: 1px solid #d8e2f2; border-radius: 6px; padding: 10px; overflow-x: auto; }
pre code { background: none; padding: 0; }
blockquote { margin: 10px 0; padding: 8px 12px; background: #fff8e8; border-left: 4px solid #c9820a; }
hr { border: none; border-top: 1px solid #d8e2f2; margin: 18px 0; }
a { color: #2f5da8; }
h1, h2, h3 { page-break-after: avoid; }
`;

function escHtml(s) {
  return s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}
function inline(text) {
  text = text.replace(/`([^`]+)`/g, '<code>$1</code>');
  text = text.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
  text = text.replace(/(?<!\*)\*([^*\n]+)\*(?!\*)/g, '<em>$1</em>');
  text = text.replace(/\[([^\]]+)\]\(([^)]+)\)/g, '<a href="$2">$1</a>');
  return text;
}
function isTableSep(line) {
  return /^\s*\|?[\s:\-|]+\|[\s:\-|]*$/.test(line) && line.indexOf('-') >= 0;
}
function splitRow(line) {
  line = line.trim();
  if (line.startsWith('|')) { line = line.slice(1); }
  if (line.endsWith('|')) { line = line.slice(0, -1); }
  return line.split('|').map(function (c) { return c.trim(); });
}
function convert(md) {
  const lines = md.replace(/\r\n/g, '\n').split('\n');
  const out = [];
  let i = 0;
  const n = lines.length;
  let inUl = false, inOl = false;
  function closeLists() {
    if (inUl) { out.push('</ul>'); inUl = false; }
    if (inOl) { out.push('</ol>'); inOl = false; }
  }
  while (i < n) {
    const line = lines[i];
    if (line.trim().startsWith('```')) {
      closeLists();
      i += 1;
      const buf = [];
      while (i < n && !lines[i].trim().startsWith('```')) { buf.push(lines[i]); i += 1; }
      i += 1;
      out.push('<pre><code>' + escHtml(buf.join('\n')) + '</code></pre>');
      continue;
    }
    if (line.trim().startsWith('|') && i + 1 < n && isTableSep(lines[i + 1])) {
      closeLists();
      const header = splitRow(line);
      i += 2;
      const rows = [];
      while (i < n && lines[i].trim().startsWith('|')) { rows.push(splitRow(lines[i])); i += 1; }
      out.push('<table><thead><tr>' + header.map(function (c) { return '<th>' + inline(escHtml(c)) + '</th>'; }).join('') +
        '</tr></thead><tbody>');
      rows.forEach(function (r) {
        out.push('<tr>' + r.map(function (c) { return '<td>' + inline(escHtml(c)) + '</td>'; }).join('') + '</tr>');
      });
      out.push('</tbody></table>');
      continue;
    }
    const mH = line.match(/^(#{1,6})\s+(.*)$/);
    if (mH) {
      closeLists();
      const lv = mH[1].length;
      out.push('<h' + lv + '>' + inline(escHtml(mH[2])) + '</h' + lv + '>');
      i += 1;
      continue;
    }
    if (/^\s*(-{3,}|\*{3,}|_{3,})\s*$/.test(line)) {
      closeLists();
      out.push('<hr>');
      i += 1;
      continue;
    }
    if (line.trim().startsWith('>')) {
      closeLists();
      const buf = [];
      while (i < n && lines[i].trim().startsWith('>')) { buf.push(lines[i].trim().replace(/^>\s?/, '')); i += 1; }
      out.push('<blockquote>' + inline(escHtml(buf.join(' '))) + '</blockquote>');
      continue;
    }
    const mUl = line.match(/^\s*[-*+]\s+(.*)$/);
    const mOl = line.match(/^\s*\d+[.)]\s+(.*)$/);
    if (mUl || mOl) {
      if (mUl && !inUl) { closeLists(); out.push('<ul>'); inUl = true; }
      if (mOl && !inOl) { closeLists(); out.push('<ol>'); inOl = true; }
      out.push('<li>' + inline(escHtml((mUl || mOl)[1])) + '</li>');
      i += 1;
      continue;
    }
    if (!line.trim()) { closeLists(); i += 1; continue; }
    closeLists();
    out.push('<p>' + inline(escHtml(line.trim())) + '</p>');
    i += 1;
  }
  closeLists();
  return out.join('\n');
}
function convertFile(p) {
  const md = fs.readFileSync(p, 'utf8');
  const title = path.basename(p, path.extname(p));
  const target = p.slice(0, -path.extname(p).length) + '.html';
  const page = '<!DOCTYPE html>\n<html lang="zh-CN">\n<head>\n<meta charset="utf-8">\n' +
    '<meta name="viewport" content="width=device-width, initial-scale=1">\n' +
    '<title>' + escHtml(title) + '</title>\n<style>' + CSS + '</style>\n</head>\n<body>\n' +
    convert(md) + '\n</body>\n</html>\n';
  fs.writeFileSync(target, page, 'utf8');
  return target;
}
function main(argv) {
  let args = argv.slice(2);
  if (!args.length) {
    args = ['需求规格说明书.md', 'A-需求分析质量验证报告.md', 'B-AI智能体使用验证报告.md'];
  }
  const done = [], missing = [];
  args.forEach(function (a) {
    if (fs.existsSync(a) && fs.statSync(a).isFile()) { done.push(convertFile(a)); }
    else { missing.push(a); }
  });
  done.forEach(function (d) { console.log('已生成: ' + d); });
  missing.forEach(function (m) { console.log('跳过（不存在）: ' + m); });
  if (done.length) {
    console.log('\n下一步：用 Edge 无头模式 --print-to-pdf 导出 PDF（见脚本头部说明）。');
  }
  return done.length ? 0 : 1;
}
process.exit(main(process.argv));
