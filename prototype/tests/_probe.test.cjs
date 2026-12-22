/**
 * 缺陷回归测试（T45~T46）
 * ==================================================================
 * T45：V-02 边界口径 + V-03 相似度打分缺陷回归（A 报告 A.7）。
 *      V-03：首版按"命中词 ÷（查询词数 + 片段词数）"计算，长片段分数被稀释；
 *            修复后按查询词命中率 + 词频加成，长片段不再被稀释。
 *      V-02：最高相似度恰好等于阈值时视为有依据（含边界，≥ 阈值作答）。
 * T46：ST-17 降级模式回归：生成服务失败（IF-02）时返回原文片段并明示降级（EX-05）。
 * 证据：运行输出归档为 attachments/evidence/E-TEST-01-自动化测试运行日志.md。
 */
const test = require('node:test');
const assert = require('node:assert/strict');

const core = require('../domain.js');
const seed = require('../seed.js');

const CLOCK = '2026-12-03T08:00:00';
function boot() { return seed.createSeedState(CLOCK); }

test('T45 V-03 回归：长片段相似度不被稀释；V-02 边界：0.55 作答、0.54 拒答', () => {
  const s = boot();
  /* 构造长片段（约 1600 字，仅在首句含查询词），验证打分不随片段长度被稀释（V-03 修复） */
  const padding = '本章其余内容为背景介绍与延伸阅读材料，与本题查询无关。';
  const longChunk = {
    id: 'TEST-LONG', docId: 'D-01', seq: 99, chapter: '测试', loc: '测试',
    text: '结构化分析方法使用数据流图（DFD）描述系统的加工与数据流动，配合数据字典对数据流与数据存储进行定义。' + padding.repeat(30),
    version: 1, review: 'normal'
  };
  const terms = core.tokenize('数据流图配合数据字典使用');
  const score = core.scoreChunk(longChunk, terms);
  assert.ok(score >= s.params.simThreshold,
    '长片段（' + longChunk.text.length + ' 字）得分 ' + score + ' 应 ≥ 阈值 ' + s.params.simThreshold + '（不被长度稀释）');
  /* V-02 边界（含边界）：恰好等于阈值 → 作答；略低于阈值 → 拒答 */
  const a = core.ask(s, 'S2023001', { courseId: 'C001', question: '数据流图是什么？', simScore: 0.55 });
  assert.equal(a.ok, true);
  assert.equal(a.question.status, 'answered', '0.55 ≥ 0.55 → 作答（ST-15）');
  assert.ok(a.question.citations.length >= 1, '作答必须至少引用 1 条切片');
  const b = core.ask(s, 'S2023003', { courseId: 'C001', question: '数据流图是什么？', simScore: 0.54 });
  assert.equal(b.ok, true);
  assert.equal(b.question.status, 'refused', '0.54 < 0.55 → 拒答（ST-16）');
});

test('T46 ST-17 降级模式回归：IF-02 生成失败时返回原文片段并明示降级', () => {
  const s = boot();
  const r = core.ask(s, 'S2023001', { courseId: 'C001', question: '数据流图是什么？' });
  assert.equal(r.ok, true);
  assert.equal(r.degraded, undefined, '正常路径不走降级');
  assert.equal(r.question.source, 'generated');
  s.flags.llmFail = true;
  const d = core.ask(s, 'S2023003', { courseId: 'C001', question: '数据流图是什么？' });
  assert.equal(d.ok, true);
  assert.equal(d.degraded, true, 'EX-05 降级模式');
  assert.equal(d.question.source, 'degraded');
  assert.match(d.question.answer, /生成服务暂不可用/, '答案栏明示降级');
  assert.ok(d.question.citations.length >= 1, '降级模式仍返回原文片段引用');
  assert.equal(d.question.status, 'answered');
  s.flags.llmFail = false;
});
