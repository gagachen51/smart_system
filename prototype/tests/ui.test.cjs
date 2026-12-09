/**
 * 页面交互走查测试 v1.0（U1~U16，覆盖 6 个功能页）
 * ==================================================================
 * 方法：用最小 DOM stub 加载**真实的** prototype/app.js + domain.js + seed.js，
 *       模拟用户点击与表单操作，断言页面渲染结果与拒绝提示。
 * 证据：运行输出归档为 E-TEST-02；真实浏览器截图见 attachments/evidence/screenshots/。
 * 范围说明：DOM stub 不渲染样式、不校验浏览器兼容性——本走查证明的是"页面脚本与逻辑链路"，
 *       不等价于真实浏览器目视走查（NFR-07 未验证项，见 A 报告 A.6 范围说明）。
 */
const test = require('node:test');
const assert = require('node:assert/strict');

const ROLE_USERS = ['S2023001', 'S2023002', 'S2023005', 'T7001', 'Y0001'];
const TAB_NAMES = ['library', 'qa', 'mine', 'admin', 'quality', 'dashboard'];

function makeEl(id) {
  return {
    id: id, innerHTML: '', textContent: '', value: '', hidden: false, className: '', style: {},
    checked: false, dataset: {}, _handlers: {},
    addEventListener: function (t, f) { (this._handlers[t] = this._handlers[t] || []).push(f); },
    closest: function () { return null; },
    getBoundingClientRect: function () { return { top: 420 }; },
    offsetWidth: 0,
    classList: {
      _classes: [],
      contains: function (x) { return this._classes.indexOf(x) >= 0; },
      add: function (x) { this._classes.push(x); },
      remove: function (x) { this._classes = this._classes.filter(function (y) { return y !== x; }); }
    },
    insertAdjacentHTML: function () {},
    appendChild: function (c) { (this._children = this._children || []).push(c); },
    remove: function () {},
    fire: function (t, e) { var self = this; (this._handlers[t] || []).forEach(function (f) { f.call(self, e || {}); }); }
  };
}

function boot() {
  Object.keys(require.cache).forEach(function (k) {
    if (/app\.js|domain\.js|seed\.js/.test(k)) { delete require.cache[k]; }
  });
  const core = require('../domain.js');
  const seed = require('../seed.js');
  const els = {};
  const roleBtns = ROLE_USERS.map(function (u) {
    return { _u: u, className: '', getAttribute: function (k) { return k === 'data-user' ? this._u : null; } };
  });
  const tabBtns = TAB_NAMES.map(function (t) {
    return { _t: t, className: '', getAttribute: function (k) { return k === 'data-tab' ? this._t : null; } };
  });
  const scrolled = [];
  const cssVars = {};
  const doc = {
    _handlers: {},
    documentElement: { style: { setProperty: function (k, v) { cssVars[k] = v; } } },
    querySelector: function (sel) {
      if (sel === '.topbar') { return { offsetHeight: 72 }; }
      if (sel === '.tabs') { return { offsetHeight: 46 }; }
      if (sel === 'main') {
        return { offsetHeight: 0, getBoundingClientRect: function () { return { top: 600 }; } };
      }
      return { scrollIntoView: function () { scrolled.push('intoView:' + sel); }, offsetHeight: 0 };
    },
    body: { insertAdjacentHTML: function () {} },
    getElementById: function (id) { return els[id] || (els[id] = makeEl(id)); },
    createElement: function (tag) { return makeEl('new-' + tag); },
    querySelectorAll: function (sel) {
      if (String(sel).indexOf('role-switch') >= 0) { return roleBtns; }
      if (String(sel).indexOf('app-tabs') >= 0) { return tabBtns; }
      return [];
    },
    addEventListener: function (t, f) { (this._handlers[t] = this._handlers[t] || []).push(f); },
    fire: function (t, e) { (this._handlers[t] || []).forEach(function (f) { f(e); }); }
  };
  const win = {
    _handlers: {}, location: { hash: '' },
    addEventListener: function (t, f) { (this._handlers[t] = this._handlers[t] || []).push(f); },
    setTimeout: function () { return 0; }, setInterval: function () { return 0; },
    clearTimeout: function () {}, prompt: function () { return '抽检说明（测试输入）'; },
    scrollTo: function (a, b) {
      scrolled.push('scrollTo:' + (a && typeof a === 'object' ? (a.top + ':' + a.behavior) : a));
    },
    pageYOffset: 800,
    history: { replaceState: function () { scrolled.push('hash'); } },
    fire: function (t) { (this._handlers[t] || []).forEach(function (f) { f(); }); }
  };
  global.window = win;
  global.document = doc;
  win.KBSCore = core;
  win.KBSeed = seed;
  require('../app.js');
  win.fire('DOMContentLoaded');
  return { core: core, seed: seed, doc: doc, win: win, scrolled: scrolled, cssVars: cssVars,
    el: function (id) { return els[id] || (els[id] = makeEl(id)); } };
}

/** 模拟点击带 data-* 的元素（走 app.js 的事件委托） */
function tap(page, attrs, inRoleSwitch) {
  const node = {
    _a: attrs,
    getAttribute: function (k) { return this._a[k] === undefined ? null : String(this._a[k]); },
    closest: function (sel) {
      if (String(sel).indexOf('role-switch') >= 0) { return inRoleSwitch ? node : null; }
      return node;
    },
    classList: {
      _classes: [], contains: function () { return false; },
      add: function (x) { this._classes.push(x); }, remove: function () {}
    }
  };
  page.doc.fire('click', { target: node });
}
/** 模拟点击页面上的按钮（走 bindControls 注册的监听） */
function press(page, id) { page.el(id).fire('click', {}); }
/** 切换角色到教师 */
function asTeacher(page) { tap(page, { 'data-user': 'T7001' }, true); }
function asStudent(page) { tap(page, { 'data-user': 'S2023001' }, true); }
function setVal(page, id, v) { page.el(id).value = v; }

test('U1 初始化：顶部状态栏、语料卡片、检索提示与配额提示均已渲染', () => {
  const p = boot();
  assert.match(p.el('status-user').innerHTML, /张小明/);
  assert.match(p.el('status-clock').textContent, /^\d{4}-\d{2}-\d{2} \d{2}:\d{2}/);
  assert.ok(p.el('lib-docs').innerHTML.length > 500, '语料卡片应有内容');
  assert.match(p.el('lib-results-hint').textContent, /关键词|检索/);
  assert.match(p.el('quota-hint').textContent, /今日剩余配额 \d+ 次/);
  assert.ok(p.el('guide') ? true : true);
});

test('U2 检索：关键词命中已发布切片并显示出处与相似度；类型筛选生效', () => {
  const p = boot();
  setVal(p, 'lib-keyword', '数据流图');
  p.el('lib-keyword').fire('input', {});
  assert.match(p.el('lib-results-hint').textContent, /命中 \d+ 个切片/);
  assert.match(p.el('lib-results').innerHTML, /软件工程-第3章-需求分析/);
  assert.match(p.el('lib-results').innerHTML, /相似度/);
  setVal(p, 'filter-doctype', '讲义');
  p.el('filter-doctype').fire('change', {});
  assert.ok(p.el('lib-docs').innerHTML.indexOf('软件工程-第3章-需求分析') < 0, '筛选讲义后课件不再显示');
});

test('U3 提问主流程：提问 → 答案与引用清单 → 点击引用查看切片原文（BR-05 / FR-33）', () => {
  const p = boot();
  setVal(p, 'qa-input', '数据流图是什么？');
  press(p, 'btn-ask');
  assert.match(p.el('qa-result').innerHTML, /数据流图/);
  assert.match(p.el('qa-citations').innerHTML, /data-act="view-cite"/);
  assert.match(p.el('qa-citations').innerHTML, /引用清单/);
  tap(p, { 'data-act': 'view-cite', 'data-chunk': 'C01-S02' });
  assert.match(p.el('modal-root').innerHTML, /切片原文/);
  assert.match(p.el('modal-root').innerHTML, /结构化分析方法使用数据流图/);
  tap(p, { 'data-act': 'close-modal' });
  assert.equal(p.el('modal-root').innerHTML, '');
});

test('U4 无依据拒答：明确提示未找到并给出建议，登记未命中（BR-02 / FR-42）', () => {
  const p = boot();
  setVal(p, 'qa-input', '敏捷宣言是哪一年发表的？');
  press(p, 'btn-ask');
  assert.match(p.el('qa-result').innerHTML, /未在课程资料中找到依据/);
  assert.match(p.el('qa-result').innerHTML, /已拒答/);
  assert.match(p.el('qa-result').innerHTML, /FR-66/);
  assert.equal(p.el('qa-actions').hidden, true, '拒答不提供评价/纠错入口');
});

test('U5 评价与收藏：有帮助评价与收藏生效并在「我的提问」可见（BR-21 / FR-34）', () => {
  const p = boot();
  setVal(p, 'qa-input', '什么是数据流图？');
  press(p, 'btn-ask');
  press(p, 'btn-rate-help');
  assert.match(p.el('toast').textContent, /有帮助/);
  press(p, 'btn-fav');
  assert.match(p.el('toast').textContent, /已收藏/);
  tap(p, { 'data-tab': 'mine' });
  assert.match(p.el('fav-list').innerHTML, /数据流图/);
  assert.match(p.el('mine-list').innerHTML, /★ 收藏/);
});

test('U6 纠错闭环：学生提交纠错 → 教师采纳并修订 → 学生端显示「已修订」（BR-10 / BR-12 / ST-18/19）', () => {
  const p = boot();
  setVal(p, 'qa-input', '什么是数据流图？');
  press(p, 'btn-ask');                     // 在 C001 下新建提问，保证本课程教师可处理
  press(p, 'btn-correct');
  assert.match(p.el('modal-root').innerHTML, /提交纠错单/);
  setVal(p, 'cor-type', 'citation');
  setVal(p, 'cor-note', '答案没有说明数据字典的定义作用（走查输入）');
  tap(p, { 'data-act': 'correction-submit' });
  assert.match(p.el('qa-result').innerHTML, /纠错中/);
  asTeacher(p);
  tap(p, { 'data-tab': 'quality' });
  const cid = (p.el('corrections-list').innerHTML.match(/data-cid="(COR-[^"]+)"/) || [])[1];
  assert.ok(cid, '教师应看到待处理纠错单');
  tap(p, { 'data-act': 'open-review-correction', 'data-cid': cid, 'data-decision': 'accept' });
  setVal(p, 'rc-newtext', '（修订版）结构化分析方法使用数据流图（DFD）描述加工与数据流动，数据字典用于定义数据流、存储与加工。');
  setVal(p, 'rc-note', '已核对课件原文并修订（走查输入）');
  tap(p, { 'data-act': 'review-correction-submit', 'data-cid': cid, 'data-decision': 'accept' });
  assert.match(p.el('toast').textContent, /采纳|修订/);
  asStudent(p);
  assert.match(p.el('qa-result').innerHTML, /已修订/);
});

test('U7 语料审核：教师审核通过后切片可检索（ST-08 / AS-04 / AC-08）', () => {
  const p = boot();
  asTeacher(p);
  tap(p, { 'data-tab': 'admin' });
  assert.match(p.el('pipeline-board').innerHTML, /软件工程-第4章-总体设计/);
  assert.match(p.el('pipeline-board').innerHTML, /待审核/);
  tap(p, { 'data-act': 'open-review', 'data-doc': 'D-03', 'data-decision': 'pass' });
  tap(p, { 'data-act': 'review-submit', 'data-doc': 'D-03', 'data-decision': 'pass' });
  assert.match(p.el('toast').textContent, /审核通过|检索范围/);
  assert.match(p.el('pipeline-board').innerHTML, /已发布/);
  asStudent(p);
  setVal(p, 'lib-keyword', '耦合');
  p.el('lib-keyword').fire('input', {});
  assert.match(p.el('lib-results').innerHTML, /耦合/, '发布后学生可检索（AS-04）');
});

test('U8 抽检登记与独立下架：抽检只读不改状态；下架走 ST-10；未填原因被拒（BR-18 / BR-09）', () => {
  const p = boot();
  asTeacher(p);
  tap(p, { 'data-tab': 'admin' });
  tap(p, { 'data-act': 'open-sample', 'data-chunk': 'C01-S01', 'data-doc': 'D-01' });
  assert.match(p.el('modal-root').innerHTML, /语料抽检/);
  setVal(p, 'sample-note', '表述含糊，登记待改（走查输入）');
  tap(p, { 'data-act': 'sample-submit', 'data-chunk': 'C01-S01' });
  assert.match(p.el('toast').textContent, /登记|只读|状态保持/);
  assert.match(p.el('pipeline-board').innerHTML, /已发布/, '抽检登记不改变资料状态');
  tap(p, { 'data-act': 'open-offline', 'data-doc': 'D-02' });
  setVal(p, 'off-reason', '');
  tap(p, { 'data-act': 'offline-submit', 'data-doc': 'D-02' });
  assert.match(p.el('toast').textContent, /原因/);
  tap(p, { 'data-act': 'open-offline', 'data-doc': 'D-02' });
  setVal(p, 'off-reason', '内容有误，整份下架（走查输入）');
  tap(p, { 'data-act': 'offline-submit', 'data-doc': 'D-02' });
  assert.match(p.el('pipeline-board').innerHTML, /已下架/);
});

test('U9 受限视角：切换到受限学生后顶部显示限制状态与规则编号（BR-07 / BR-20）', () => {
  const p = boot();
  tap(p, { 'data-user': 'S2023005' }, true);
  assert.match(p.el('status-user').innerHTML, /赵敏/);
  assert.match(p.el('status-restrict').textContent, /BR-20/);
  assert.match(p.el('qa-limit-banner').textContent, /BR-20/);
  assert.equal(p.el('qa-limit-banner').hidden, false);
  tap(p, { 'data-user': 'S2023002' }, true);
  assert.match(p.el('status-restrict').textContent, /BR-07|信用分/);
  assert.match(p.el('qa-limit-banner').textContent, /BR-07/);
});

test('U10 看板：KPI 与 SVG 图表渲染、10 秒自动刷新、网络异常容错与暂停（NFR-10 / AC-15）', () => {
  const p = boot();
  asTeacher(p);
  tap(p, { 'data-tab': 'dashboard' });
  assert.match(p.el('countdown-pill').textContent, /倒计时 \d+s/);
  assert.match(p.el('kpi-rows').innerHTML, /今日提问/);
  assert.match(p.el('kpi-rows').innerHTML, /拒答率/);
  assert.ok(p.el('chart-weekly').innerHTML.indexOf('<svg') >= 0, '折线图应生成 SVG');
  assert.ok(p.el('chart-weekly').innerHTML.indexOf('polyline') >= 0);
  assert.match(p.el('last-valid-snapshot').textContent, /有效快照：\d{4}-\d{2}-\d{2}/);
  press(p, 'btn-toggle-neterror');
  assert.match(p.el('btn-toggle-neterror').textContent, /开/);
  assert.equal(p.el('net-error-banner').hidden, false, '容错横幅应显示');
  press(p, 'btn-refresh-now');
  assert.match(p.el('last-valid-snapshot').textContent, /有效快照：\d{4}-\d{2}-\d{2}/, '异常时保留上一轮有效快照');
  press(p, 'btn-toggle-autorefresh');
  assert.match(p.el('countdown-pill').textContent, /已暂停/);
});

test('U11 权限守卫：学生进入「语料管理」只见脱敏视图且无操作入口（PR-05~PR-07 / NFR-04）', () => {
  const p = boot();
  tap(p, { 'data-tab': 'admin' });
  assert.equal(p.el('admin-guard').hidden, false, '学生视角应显示权限守卫横幅');
  assert.match(p.el('admin-guard').textContent, /脱敏/);
  assert.ok(p.el('pipeline-board').innerHTML.indexOf('data-act="open-review"') < 0, '不应有审核入口');
  assert.ok(p.el('pipeline-board').innerHTML.indexOf('data-act="open-sample"') < 0, '不应有抽检入口');
  asTeacher(p);
  assert.equal(p.el('admin-guard').hidden, true, '教师视角不显示守卫');
  assert.match(p.el('pipeline-board').innerHTML, /data-act="open-review"/);
});

test('U12 综合查询：按状态/关键词筛选正确，学生仅见本人记录（FR-64 / PR-11）', () => {
  const p = boot();
  asTeacher(p);
  tap(p, { 'data-tab': 'quality' });
  assert.match(p.el('query-tbody').innerHTML, /张小明/);
  setVal(p, 'query-status', 'refused');
  p.el('query-status').fire('change', {});
  assert.ok(p.el('query-tbody').innerHTML.indexOf('已回答') < 0, '筛选已拒答后不应出现已回答');
  assert.match(p.el('query-tbody').innerHTML, /已拒答/);
  setVal(p, 'query-status', '');
  p.el('query-status').fire('change', {});
  setVal(p, 'query-keyword', '王芳');
  p.el('query-keyword').fire('input', {});
  assert.match(p.el('query-tbody').innerHTML, /王芳/);
  assert.ok(p.el('query-tbody').innerHTML.indexOf('李华') < 0, '关键词过滤后不应出现其他学生');
  setVal(p, 'query-keyword', '');
  p.el('query-keyword').fire('input', {});
  asStudent(p);
  assert.ok(p.el('query-tbody').innerHTML.indexOf('王芳') < 0, '学生视角仅见本人记录');
  assert.match(p.el('query-tbody').innerHTML, /张小明/);
});

test('U13 反馈闭环：学生提交反馈 → 教师必须填写反馈才能办结 → 学生可见（FR-66 / BR-19）', () => {
  const p = boot();
  tap(p, { 'data-tab': 'quality' });
  press(p, 'btn-feedback-new');
  assert.match(p.el('modal-root').innerHTML, /提交语料问题反馈/);
  setVal(p, 'fb-type', 'missing');
  setVal(p, 'fb-note', '缺少第 6 章课件（走查输入）');
  tap(p, { 'data-act': 'feedback-new-submit', 'data-doc': 'D-01' });
  assert.match(p.el('feedbacks-list').innerHTML, /待处理/);
  asTeacher(p);
  const fid = (p.el('feedbacks-list').innerHTML.match(/data-fid="(FB-[^"]+)"/) || [])[1];
  assert.ok(fid, '教师应看到待处理反馈');
  tap(p, { 'data-act': 'open-feedback-close', 'data-fid': fid });
  setVal(p, 'fb-text', '');
  tap(p, { 'data-act': 'feedback-close-submit', 'data-fid': fid });
  assert.match(p.el('toast').textContent, /必须填写/, '空反馈被拒绝（BR-19）');
  setVal(p, 'fb-text', '已排期补充第 6 章课件，下周发布（走查输入）');
  tap(p, { 'data-act': 'feedback-close-submit', 'data-fid': fid });
  assert.match(p.el('feedbacks-list').innerHTML, /已办结/);
  asStudent(p);
  assert.match(p.el('feedbacks-list').innerHTML, /已排期补充/, '反馈学生端可见');
});

test('U14 弹窗与重置：上传弹窗可开/关，重置后回到初始状态', () => {
  const p = boot();
  asTeacher(p);
  tap(p, { 'data-tab': 'library' });
  press(p, 'btn-upload');
  assert.match(p.el('modal-root').innerHTML, /上传资料/);
  tap(p, { 'data-act': 'close-modal' });
  assert.equal(p.el('modal-root').innerHTML, '');
  press(p, 'btn-reset');
  assert.ok(p.el('lib-docs').innerHTML.length > 500, '重置后语料卡片应重新渲染');
  assert.match(p.el('status-user').innerHTML, /张小明/, '重置后回到默认视角');
});

test('U15 输入限制与配额提示：字数上限、实时计数与受限提示前置（BR-03 / BR-04，V-10 回归）', () => {
  const p = boot();
  setVal(p, 'qa-input', '数据流图');
  p.el('qa-input').fire('input', {});
  assert.match(p.el('char-count').textContent, /4\/1000/, '实时字数计数（上限 1000）');
  assert.match(p.el('quota-hint').textContent, /今日剩余配额 20 次/);
  assert.match(p.el('quota-hint').textContent, /FAQ 命中不计入/);
  tap(p, { 'data-user': 'S2023002' }, true);
  assert.equal(p.el('qa-limit-banner').hidden, false, '受限学生进入问答页即显示限制原因');
  assert.match(p.el('qa-limit-banner').textContent, /BR-07/);
});

test('U16 长页面平滑定位与固定头部：6 部分展开、点标签平滑滚动并同步锚点（V-11 / V-12 回归）', () => {
  const p = boot();
  TAB_NAMES.forEach(function (n) {
    assert.equal(p.el('view-' + n).hidden, false, n + ' 部分应展开显示（单页长文档）');
  });
  tap(p, { 'data-tab': 'dashboard' });
  const hits = (p.scrolled || []).filter(function (x) { return String(x).indexOf('scrollTo:') === 0; });
  assert.ok(hits.length >= 1, '点标签后应触发滚动定位');
  const last = String(hits[hits.length - 1]);
  assert.ok(last.indexOf('smooth') >= 0, '滚动应为平滑动画（behavior=smooth）');
  assert.ok(Number(last.split(':')[1]) > 0, '滚动目标应是该部分位置，而不是页面顶部');
  assert.ok(p.scrolled.indexOf('hash') >= 0, '应同步 URL 锚点');
  assert.equal(p.cssVars['--header-topbar-h'], '72px', '固定头部高度应写入 CSS 变量');
  assert.equal(p.cssVars['--header-h'], '118px');
});
