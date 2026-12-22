/**
 * 面向课程学习的智能问答与知识检索系统 · 页面逻辑（原型 v1.0）
 * =================================================
 * 页面只负责展示与调用；全部业务判断都在 domain.js（规则唯一实现处）。
 * 支持深层链接：index.html?u=S2023001#qa（u=视角，#=功能页），便于演示与截图取证。
 */
(function () {
  'use strict';
  var core = window.KBSCore;
  var seed = window.KBSeed;

  var TABS = ['library', 'qa', 'mine', 'admin', 'quality', 'dashboard'];
  var ROLE_USERS = ['S2023001', 'S2023002', 'S2023005', 'T7001', 'Y0001'];

  var state = seed.createSeedState();
  var ui = {
    user: 'S2023001',
    tab: 'library',
    libCourse: 'C001', qaCourse: 'C001', dashCourse: 'C001',
    lastQid: '', netError: false, autoRefresh: true, countdown: 10,
    lastSnapshot: '', timer: 0
  };

  function el(id) { return document.getElementById(id); }
  function esc(s) { return core.esc(s); }

  /* ---------- 顶部状态栏 ---------- */
  function renderStatus() {
    var u = core.findUser(state, ui.user);
    el('status-user').innerHTML = '当前视角：<b>' + esc(u.name) + '</b>（' + core.ROLE_LABEL[u.role] + ' ' + esc(u.id) + '）';
    el('status-clock').textContent = core.fmtDT(core.now(state)) + '（模拟时钟）';
    var lim = core.limitActive(state, ui.user);
    var pill = el('status-restrict');
    if (lim) {
      var rule = { credit: 'BR-07', consecutive: 'BR-15', abuse: 'BR-20' }[lim.type];
      pill.hidden = false;
      pill.textContent = '提问受限：' + lim.reason + '（' + rule + '）';
    } else { pill.hidden = true; }
  }
  function renderRoleSwitch() {
    var html = '';
    ROLE_USERS.forEach(function (id) {
      var u = core.findUser(state, id);
      html += '<button data-user="' + id + '" class="' + (ui.user === id ? 'on' : '') + '">' +
        esc(u.name) + '·' + core.ROLE_LABEL[u.role] + '</button>';
    });
    el('role-switch').innerHTML = html;
  }

  /* ---------- ① 资料与检索 ---------- */
  function renderLibrary() {
    var isTeacher = core.findUser(state, ui.user).role === 'teacher';
    var courses = core.visibleCourseIds(state, ui.user);
    fillCourseSelect('lib-course', courses, ui.libCourse);
    ui.libCourse = el('lib-course').value;
    el('btn-upload').hidden = !isTeacher;
    var doctype = el('filter-doctype').value;
    var docs = state.documents.filter(function (d) {
      return d.courseId === ui.libCourse && (!doctype || d.docType === doctype);
    });
    var html = '';
    docs.forEach(function (d) {
      var st = core.DOC_LABEL[d.status];
      var cls = d.status === 'published' ? 'ok' : (d.status === 'offline' ? 'err' : 'warn');
      var cnt = state.chunks.filter(function (c) { return c.docId === d.id; }).length;
      html += '<div class="card"><b>' + esc(d.title) + '</b>' +
        '<span class="badge ' + cls + '">' + st + '</span>' +
        '<span class="badge info">' + esc(d.docType) + '</span>' +
        '<span class="badge info">v' + d.version + '</span>' +
        (d.status === 'offline' ? '<span class="badge err">原因：' + esc(d.offlineReason) + '</span>' : '') +
        '<div class="meta">' + esc(d.chapter) + ' · ' + cnt + ' 个切片 · 上传 ' + esc(d.uploadedAt) +
        (isTeacher && d.status === 'process_failed' ?
          ' · <button data-act="retry" data-doc="' + d.id + '">重试流水线</button>' : '') +
        '</div></div>';
    });
    el('lib-docs').innerHTML = html || '<div class="card">本课程暂无语料。</div>';
    renderSearch();
  }
  function renderSearch() {
    var kw = el('lib-keyword').value;
    var r = core.search(state, ui.user, { courseId: ui.libCourse, keyword: kw, minScore: 0.1 });
    if (!r.ok) {
      el('lib-results-hint').textContent = r.message;
      el('lib-results').innerHTML = '';
      return;
    }
    el('lib-results-hint').textContent = kw ?
      ('关键词「' + kw + '」命中 ' + r.results.length + ' 个切片（仅已发布语料，AS-04；topK≤' + state.params.topK + '，BR-05）') :
      '输入关键词检索已发布切片；检索不受每日配额限制（BR-03 只限制智能提问）。';
    var html = '';
    r.results.forEach(function (x) {
      html += '<div class="card"><b>《' + esc(x.docTitle) + '》</b>' + esc(x.chapter) + ' · ' + esc(x.loc) +
        '<span class="badge info">相似度 ' + x.score.toFixed(2) + '</span>' +
        '<div class="cite" data-act="view-cite" data-chunk="' + esc(x.chunkId) + '">「' + esc(String(x.snippet).slice(0, 120)) + '…」<div class="meta">点击查看切片原文（' + esc(x.chunkId) + '）</div></div></div>';
    });
    el('lib-results').innerHTML = html || (kw ? '<div class="card">未命中。可更换关键词，或到「质量与反馈」提交语料反馈（FR-66）。</div>' : '');
  }

  /* ---------- ② 智能问答 ---------- */
  function renderQa() {
    var courses = core.visibleCourseIds(state, ui.user);
    fillCourseSelect('qa-course', courses, ui.qaCourse);
    ui.qaCourse = el('qa-course').value;
    var u = core.findUser(state, ui.user);
    var isStudent = u.role === 'student';
    el('qa-input').disabled = !isStudent;
    el('btn-ask').disabled = !isStudent;
    el('quota-hint').textContent = isStudent ?
      ('今日剩余配额 ' + core.quotaLeft(state, ui.user) + ' 次（BR-03，FAQ 命中不计入）') :
      '教师请使用「资料与检索」的关键词检索（PR-02）。';
    var lim = core.limitActive(state, ui.user);
    var banner = el('qa-limit-banner');
    if (lim && isStudent) {
      var rule = { credit: 'BR-07', consecutive: 'BR-15', abuse: 'BR-20' }[lim.type];
      banner.hidden = false;
      banner.textContent = '提问功能受限：' + lim.reason + (lim.until ? '，至 ' + lim.until : '') + '（' + rule + '）。可通过申诉（BR-17）或恢复信用分解除。';
    } else { banner.hidden = true; }
    if (!ui.lastQid) {
      var mine = core.listQuestions(state, ui.user, {});
      if (mine.ok && mine.rows.length) { ui.lastQid = mine.rows[0].id; }
    }
    renderQaResult();
  }
  function renderQaResult() {
    var q = ui.lastQid ? core.findQuestion(state, ui.lastQid) : null;
    var box = el('qa-result'), act = el('qa-actions'), cites = el('qa-citations');
    if (!q || q.userId !== ui.user) {
      box.innerHTML = '<div class="card">尚无提问结果。输入问题后点击「提问」。</div>';
      act.hidden = true; cites.innerHTML = '';
      return;
    }
    var stBadge = { answered: 'ok', refused: 'err', correcting: 'warn' }[q.status] || 'info';
    var srcLabel = { generated: '检索生成', faq: '课程问答集', degraded: '降级模式（仅原文）' }[q.source] || q.source;
    var html = '<div class="card"><b>问：</b>' + esc(q.question) +
      '<div class="meta">编号 ' + esc(q.id) + ' · ' + esc(q.askedAt) + ' · 状态 <span class="badge ' + stBadge + '">' + core.Q_LABEL[q.status] + '</span>' +
      ' · 来源 <span class="badge info">' + srcLabel + '</span>' +
      (q.revised ? ' <span class="badge warn">已修订（BR-12）</span>' : '') +
      (q.favorite ? ' <span class="badge warn">★ 已收藏</span>' : '') +
      (q.rating ? ' <span class="badge ' + (q.rating === 'helpful' ? 'ok' : 'err') + '">' + (q.rating === 'helpful' ? '有帮助' : '无帮助：' + core.UNHELP_REASON_LABEL[q.ratingReason]) + '</span>' : '') +
      '</div><div style="margin-top:6px"><b>答：</b>' + esc(q.answer).replace(/\n/g, '<br>') + '</div></div>';
    box.innerHTML = html;
    var ch = '';
    (q.citations || []).forEach(function (c) {
      var offline = core.citationsOf(state, q).filter(function (x) { return x.no === c.no; })[0];
      ch += '<div class="card"><div class="cite" data-act="view-cite" data-chunk="' + esc(c.chunkId) + '">[' + c.no + '] 《' + esc(c.docTitle) + '》' + esc(c.chapter) + ' · ' + esc(c.loc) +
        ' <span class="badge info">相似度 ' + Number(c.score).toFixed(2) + '</span>' +
        (offline && offline.offline ? '<span class="badge err">片段已下架（BR-09）</span>' : '') +
        '<div class="meta">「' + esc(c.snippet) + '」点击查看原文</div></div></div>';
    });
    cites.innerHTML = ch ? '<h3>参考来源卡片（引用清单，BR-05；点击核对原文）</h3>' + ch : '';
    act.hidden = !(q.status === 'answered' && core.findUser(state, ui.user).role === 'student');
    if (!act.hidden) {
      el('btn-fav').textContent = q.favorite ? '★ 已收藏' : '☆ 收藏';
    }
  }

  /* ---------- ③ 我的提问 ---------- */
  function renderMine() {
    var mine = core.listQuestions(state, ui.user, {});
    var html = '';
    if (mine.ok) {
      mine.rows.forEach(function (q) {
        var cls = { answered: 'ok', refused: 'err', correcting: 'warn' }[q.status] || 'info';
        html += '<div class="card"><b>' + esc(q.question) + '</b>' +
          '<span class="badge ' + cls + '">' + core.Q_LABEL[q.status] + '</span>' +
          (q.favorite ? '<span class="badge warn">★ 收藏</span>' : '') +
          '<div class="meta">' + esc(q.id) + ' · ' + esc(q.askedAt) + ' · ' + esc(String(q.answer).slice(0, 60)) + '…' +
          ' · <button data-act="del-q" data-id="' + esc(q.id) + '">删除（BR-13）</button>' +
          ' · <button data-act="view-q" data-id="' + esc(q.id) + '">查看</button></div></div>';
      });
    }
    el('mine-list').innerHTML = html || '<div class="card">暂无提问。</div>';
    var favs = '';
    if (mine.ok) {
      mine.rows.filter(function (q) { return q.favorite; }).forEach(function (q) {
        favs += '<div class="card">★ <b>' + esc(q.question) + '</b><div class="meta">' + esc(String(q.answer).slice(0, 80)) + '…</div></div>';
      });
    }
    el('fav-list').innerHTML = favs || '<div class="card">暂无收藏。在问答页点「☆ 收藏」加入。</div>';
  }

  /* ---------- ④ 语料管理（教师） ---------- */
  function renderAdmin() {
    var u = core.findUser(state, ui.user);
    var guard = el('admin-guard');
    var isTeacher = u.role === 'teacher';
    guard.hidden = isTeacher;
    if (!isTeacher) {
      guard.textContent = '权限提示：语料管理仅本课程教师可用（PR-05/PR-06/PR-07/PR-17）。以下为脱敏展示，不提供任何操作入口；越权请求将被服务端拒绝且不产生数据变化。';
      el('pipeline-board').innerHTML = '<div class="card">（脱敏视图）本课程共有 ' +
        state.documents.filter(function (d) { return d.courseId === ui.libCourse; }).length +
        ' 份资料，其中已发布 ' +
        state.documents.filter(function (d) { return d.courseId === ui.libCourse && d.status === 'published'; }).length +
        ' 份。学生无权查看切片明细与执行管理操作（NFR-04 服务端逐请求校验）。</div>';
      return;
    }
    var html = '';
    state.documents.filter(function (d) { return d.courseId === ui.libCourse; }).forEach(function (d) {
      var cls = d.status === 'published' ? 'ok' : (d.status === 'offline' || d.status === 'rejected' ? 'err' : 'warn');
      var cnt = state.chunks.filter(function (c) { return c.docId === d.id; }).length;
      html += '<div class="card"><b>' + esc(d.title) + '</b><span class="badge ' + cls + '">' + core.DOC_LABEL[d.status] + '</span>' +
        '<div class="meta">' + cnt + ' 个切片';
      if (d.status === 'pending_review') {
        html += ' · <button data-act="open-review" data-doc="' + d.id + '" data-decision="pass">审核通过（ST-08）</button>' +
          ' <button data-act="open-review" data-doc="' + d.id + '" data-decision="reject">驳回（ST-09）</button>';
      }
      if (d.status === 'process_failed') {
        html += ' · <button data-act="retry" data-doc="' + d.id + '">重试（ST-04/ST-07）</button>';
      }
      if (d.status === 'published') {
        var firstChunk = state.chunks.filter(function (c) { return c.docId === d.id; })[0];
        html += ' · <button data-act="open-sample" data-chunk="' + esc(firstChunk ? firstChunk.id : '') + '" data-doc="' + d.id + '">抽检（BR-18）</button>' +
          ' <button data-act="open-offline" data-doc="' + d.id + '">下架（ST-10）</button>';
      }
      if (d.status === 'offline') { html += ' · 原因：' + esc(d.offlineReason); }
      if (d.status === 'rejected') { html += ' · 驳回理由：' + esc(d.rejectNote); }
      html += '</div></div>';
    });
    el('pipeline-board').innerHTML = html || '<div class="card">本课程暂无语料。</div>';
  }

  /* ---------- ⑤ 质量与反馈 ---------- */
  function renderQuality() {
    var u = core.findUser(state, ui.user);
    var isTeacher = u.role === 'teacher';
    el('btn-faq-add').hidden = !isTeacher;
    el('btn-feedback-new').hidden = u.role !== 'student';
    renderQuery();
    var ch = '';
    core.listCorrections(state, ui.user, {}).rows.forEach(function (c) {
      var q = core.findQuestion(state, c.questionId);
      var cls = c.status === 'accepted' ? 'ok' : (c.status === 'rejected' ? 'err' : 'warn');
      ch += '<div class="card"><b>' + esc(c.id) + '</b> <span class="badge ' + cls + '">' +
        (c.status === 'pending' ? '待处理' : c.status === 'accepted' ? '已采纳' : '已驳回') + '</span>' +
        '<div class="meta">提问 ' + esc(c.questionId) + '（' + esc(q ? q.question : '') + '）· 提交人 ' + esc(core.userLabel(state, c.userId)) +
        ' · 类型：' + esc(c.errTypeLabel) + ' · ' + esc(c.createdAt) + '</div>' +
        '<div>说明：' + esc(c.note) + '</div>' +
        (c.reviewNote ? '<div class="meta">处理意见（' + esc(c.reviewedBy) + '）：' + esc(c.reviewNote) + '</div>' : '') +
        (isTeacher && c.status === 'pending' ?
          ' <button data-act="open-review-correction" data-cid="' + esc(c.id) + '" data-decision="accept">采纳并修订（ST-19）</button>' +
          ' <button data-act="open-review-correction" data-cid="' + esc(c.id) + '" data-decision="reject">驳回</button>' : '') +
        '</div>';
    });
    el('corrections-list').innerHTML = ch || '<div class="card">暂无纠错单。</div>';
    var fh = '';
    state.feedbacks.forEach(function (f) {
      var mine = f.userId === ui.user;
      if (u.role === 'student' && !mine) { return; }
      fh += '<div class="card"><b>' + esc(f.id) + '</b> <span class="badge ' + (f.status === 'closed' ? 'ok' : 'warn') + '">' +
        (f.status === 'closed' ? '已办结' : '待处理') + '</span>' +
        '<div class="meta">资料 ' + esc(f.docId) + ' · ' + esc(core.userLabel(state, f.userId)) + ' · ' + esc(f.note) + '</div>' +
        (f.feedback ? '<div>教师反馈（' + esc(f.feedbackBy) + '）：' + esc(f.feedback) + '</div>' : '') +
        (isTeacher && f.status === 'pending' ? ' <button data-act="open-feedback-close" data-fid="' + esc(f.id) + '">填写反馈并办结（BR-19）</button>' : '') +
        '</div>';
    });
    el('feedbacks-list').innerHTML = fh || '<div class="card">暂无反馈。</div>';
    var ah = '';
    state.violations.filter(function (v) { return v.status === 'appealing'; }).forEach(function (v) {
      ah += '<div class="card"><b>' + esc(v.id) + '</b> <span class="badge warn">申诉中</span>' +
        '<div class="meta">' + esc(core.userLabel(state, v.userId)) + ' · ' + esc(v.typeLabel) + '（' + v.points + ' 分）· 申诉理由：' + esc(v.appealReason) + '</div>' +
        (isTeacher ? ' <button data-act="open-appeal" data-vio="' + esc(v.id) + '" data-decision="accept">申诉成立（BR-17）</button>' +
          ' <button data-act="open-appeal" data-vio="' + esc(v.id) + '" data-decision="reject">维持违规</button>' : '') +
        '</div>';
    });
    el('appeals-list').innerHTML = ah || '<div class="card">暂无待处理的申诉。</div>';
    var uh = '';
    state.users.filter(function (x) { return x.role === 'student'; }).forEach(function (x) {
      var lim = core.limitActive(state, x.id);
      uh += '<tr><td>' + esc(x.id) + '</td><td>' + esc(x.name) + '</td><td>' + x.credit + '</td><td>' +
        (lim ? '<span class="badge err">' + esc(lim.reason) + '</span>' : '<span class="badge ok">正常</span>') + '</td><td>' +
        (isTeacher ?
          '<button data-act="open-abuse" data-user="' + esc(x.id) + '">登记滥用（BR-06）</button> ' +
          '<button data-act="open-restrict" data-user="' + esc(x.id) + '" data-mode="' + (lim ? 'off' : 'on') + '">' +
          (lim ? '解除限制' : '人工限制') + '</button>' : '—') +
        '</td></tr>';
    });
    el('users-tbody').innerHTML = uh;
    var fl = '';
    var att = core.attentionList(state, ui.user, ui.libCourse);
    if (att.ok) {
      att.rows.forEach(function (x) {
        fl += '<div class="card"><b>' + esc(x.chunkId) + '</b> <span class="badge warn">待复核关注（只读）</span>' +
          '<div class="meta">《' + esc(x.docTitle) + '》' + esc(x.chapter) + ' · ' + esc(x.loc) +
          ' · 无帮助 ' + x.unhelp + '/' + x.total + '（' + x.rate + '% ≥ 50%，BR-21）</div>' +
          '<div class="hint">只读统计，不改变资料/切片状态；确需处理请走「强制下架（ST-10）」。</div></div>';
      });
      att.samples.forEach(function (x) {
        fl += '<div class="card"><b>' + esc(x.chunkId) + '</b> <span class="badge info">抽检记录（只读）</span>' +
          '<div class="meta">《' + esc(x.docTitle) + '》' + esc(x.chapter) + ' · ' + esc(x.loc) + ' · ' + esc(x.at) + '</div>' +
          '<div>' + esc(x.note) + '</div></div>';
      });
    }
    el('flagged-list').innerHTML = fl || '<div class="card">暂无低分关注或抽检记录（只读统计，不改变语料状态）。</div>';
    var fq = '';
    state.faqs.forEach(function (f) {
      fq += '<div class="card"><b>' + esc(f.question) + '</b><span class="badge info">FAQ ' + esc(f.id) + '</span>' +
        '<div>' + esc(f.answer) + '</div><div class="meta">关键词：' + esc((f.keywords || []).join('、')) + '</div></div>';
    });
    el('faq-list').innerHTML = fq || '<div class="card">暂无 FAQ 条目。</div>';
  }
  function renderQuery() {
    var filters = {
      status: el('query-status').value, source: el('query-source').value,
      keyword: el('query-keyword').value
    };
    var r = core.listQuestions(state, ui.user, filters);
    var rows = '';
    if (r.ok) {
      r.rows.forEach(function (q) {
        rows += '<tr><td>' + esc(q.id) + '</td><td>' + esc(core.userLabel(state, q.userId)) + '</td><td>' + esc(q.courseId) +
          '</td><td>' + esc(String(q.question).slice(0, 40)) + '</td><td>' + core.Q_LABEL[q.status] +
          '</td><td>' + ({ generated: '检索生成', faq: '课程问答集', degraded: '降级模式' }[q.source] || q.source) + '</td></tr>';
      });
    }
    el('query-tbody').innerHTML = rows || '<tr><td colspan="6">无匹配记录（按角色过滤可见范围，PR-11）。</td></tr>';
  }

  /* ---------- ⑥ 运营看板 ---------- */
  function renderDashboard() {
    var u = core.findUser(state, ui.user);
    var guardAllowed = u.role === 'teacher' || u.role === 'sysadmin';
    var dashCourse = el('dash-course');
    var courses = u.role === 'sysadmin' ? state.courses.map(function (c) { return c.id; }) : core.visibleCourseIds(state, ui.user);
    var optHtml = (u.role === 'sysadmin' ? '<option value="">全部课程（全局）</option>' : '');
    courses.forEach(function (c) {
      var name = (core.findCourse(state, c) || {}).name || c;
      optHtml += '<option value="' + c + '">' + c + ' ' + esc(name) + '</option>';
    });
    dashCourse.innerHTML = optHtml;
    dashCourse.value = courses.indexOf(ui.dashCourse) >= 0 || u.role === 'sysadmin' ? ui.dashCourse : (courses[0] || '');
    ui.dashCourse = dashCourse.value;
    if (!guardAllowed) {
      el('kpi-rows').innerHTML = '<div class="card">学生无权查看看板与统计（PR-12）。</div>';
      el('chart-weekly').innerHTML = ''; el('chart-top').innerHTML = '';
      el('countdown-pill').textContent = '—';
      return;
    }
    refreshDashboard();
  }
  function refreshDashboard() {
    var u = core.findUser(state, ui.user);
    if (!(u.role === 'teacher' || u.role === 'sysadmin')) { return; }
    if (ui.netError) {
      el('net-error-banner').hidden = false;
      el('countdown-pill').textContent = ui.autoRefresh ? ('倒计时 ' + ui.countdown + 's（容错模式）') : '已暂停自动刷新';
      return; /* NFR-10：失败时保留上一轮有效快照 */
    }
    el('net-error-banner').hidden = true;
    var r = core.dashboard(state, ui.user, ui.dashCourse || '');
    if (!r.ok) {
      el('kpi-rows').innerHTML = '<div class="card">' + esc(r.message) + '</div>';
      return;
    }
    var k = r.kpis;
    el('kpi-rows').innerHTML =
      kpi('今日提问', k.todayAsks) + kpi('累计提问', k.totalAsks) + kpi('命中率', k.hitRate + '%') +
      kpi('拒答率', k.refuseRate + '%') + kpi('待审核资料', k.pendingReviews) + kpi('未处理纠错', k.openCorrections) +
      kpi('待复核关注', k.attentionCount);
    el('last-valid-snapshot').textContent = '有效快照：' + core.fmtDT(core.now(state)) + ' · 范围：' + r.scope + '（教师仅本课程汇总，PR-12）';
    ui.lastSnapshot = el('last-valid-snapshot').textContent;
    el('chart-weekly').innerHTML = lineChart(r.days, [
      { name: '提问量', data: r.askSeries, color: '#2f5da8' },
      { name: '拒答量', data: r.refuseSeries, color: '#c0392b' }
    ]);
    var maxC = 1;
    r.topChunks.forEach(function (x) { if (x.count > maxC) { maxC = x.count; } });
    el('chart-top').innerHTML = r.topChunks.map(function (x) {
      return '<div class="row" style="margin:2px 0"><span style="flex:1">' + esc(x.title) + ' · ' + esc(x.chunkId) + '</span>' +
        '<span class="badge info">' + x.count + ' 次</span></div>';
    }).join('') || '<div class="hint">暂无引用数据。</div>';
    el('countdown-pill').textContent = ui.autoRefresh ? ('倒计时 ' + ui.countdown + 's') : '已暂停自动刷新';
    function kpi(label, val) { return '<div class="kpi"><b>' + val + '</b><span>' + label + '</span></div>'; }
  }
  /* 纯 SVG 手写折线图（零依赖、离线可用） */
  function lineChart(labels, series) {
    var w = 460, h = 180, pad = 30;
    var all = [];
    series.forEach(function (s) { all = all.concat(s.data); });
    var maxV = Math.max(1, Math.max.apply(null, all));
    function pts(data) {
      return data.map(function (v, i) {
        var x = pad + i * ((w - pad * 2) / Math.max(1, data.length - 1));
        var y = h - pad - (v / maxV) * (h - pad * 2);
        return x.toFixed(1) + ',' + y.toFixed(1);
      }).join(' ');
    }
    var svg = '<svg viewBox="0 0 ' + w + ' ' + h + '" width="100%" height="180">';
    svg += '<line x1="' + pad + '" y1="' + (h - pad) + '" x2="' + (w - pad) + '" y2="' + (h - pad) + '" stroke="#c8d4e8"/>';
    labels.forEach(function (lb, i) {
      var x = pad + i * ((w - pad * 2) / Math.max(1, labels.length - 1));
      svg += '<text x="' + x + '" y="' + (h - 8) + '" font-size="10" text-anchor="middle" fill="#64748b">' + esc(lb) + '</text>';
    });
    series.forEach(function (s) {
      svg += '<polyline fill="none" stroke="' + s.color + '" stroke-width="2" points="' + pts(s.data) + '"/>';
      s.data.forEach(function (v, i) {
        var x = pad + i * ((w - pad * 2) / Math.max(1, s.data.length - 1));
        var y = h - pad - (v / maxV) * (h - pad * 2);
        svg += '<circle cx="' + x.toFixed(1) + '" cy="' + y.toFixed(1) + '" r="3" fill="' + s.color + '"/>';
      });
    });
    series.forEach(function (s, i) {
      svg += '<text x="' + (pad + i * 90) + '" y="14" font-size="11" fill="' + s.color + '">● ' + esc(s.name) + '</text>';
    });
    svg += '</svg>';
    return svg;
  }

  /* ---------- 通用 ---------- */
  function fillCourseSelect(id, courses, def) {
    var selEl = el(id);
    var html = '';
    courses.forEach(function (c) {
      var name = (core.findCourse(state, c) || {}).name || c;
      html += '<option value="' + c + '">' + c + ' ' + esc(name) + '</option>';
    });
    selEl.innerHTML = html || '<option value="">（无可见课程）</option>';
    selEl.value = courses.indexOf(def) >= 0 ? def : (courses[0] || '');
  }
  var toastTimer = 0;
  function toast(msg) {
    var t = el('toast');
    t.textContent = msg;
    t.hidden = false;
    if (window.clearTimeout) { window.clearTimeout(toastTimer); }
    toastTimer = window.setTimeout(function () { t.hidden = true; }, 2600);
  }
  function openModal(title, body) {
    el('modal-root').innerHTML =
      '<div class="modal-mask" data-act="mask"><div class="modal"><h4>' + title + '</h4>' + body +
      '<div class="actions"><button data-act="close-modal">关闭</button></div></div></div>';
  }
  function closeModal() { el('modal-root').innerHTML = ''; }

  /* ---------- 交互动作 ---------- */
  function switchUser(id) {
    ui.user = id;
    ui.lastQid = '';
    renderAll();
  }
  /* V-11/V-12：切页后视口归位 + 固定头部高度动态测量 */
  function switchTab(name) {
    if (TABS.indexOf(name) < 0) { name = 'library'; }
    ui.tab = name;
    var btns = document.querySelectorAll('#app-tabs button');
    for (var i = 0; i < btns.length; i++) {
      btns[i].className = btns[i].getAttribute('data-tab') === name ? 'on' : '';
    }
    var view = el('view-' + name);
    if (view && view.getBoundingClientRect) {
      /* snap=1：瞬时定位（供截图取证/深层链接演示使用）；默认平滑滚动 */
      var snap = /[?&]snap=1/.test(String(window.location.search || ''));
      var top = view.getBoundingClientRect().top + (window.pageYOffset || 0) - 126;
      window.scrollTo({ top: Math.max(0, top), behavior: snap ? 'auto' : 'smooth' });
    }
    if (window.history && window.history.replaceState) {
      window.history.replaceState(null, '', '#' + name);
    }
    if (name === 'dashboard') { renderDashboard(); }
  }
  function syncHeaderHeight() {
    var topbar = document.querySelector('.topbar');
    var tabs = document.querySelector('.tabs');
    var th = (topbar && topbar.offsetHeight) || 72;
    var bh = (tabs && tabs.offsetHeight) || 46;
    document.documentElement.style.setProperty('--header-topbar-h', th + 'px');
    document.documentElement.style.setProperty('--header-h', (th + bh) + 'px');
  }
  function renderAll() {
    renderRoleSwitch();
    renderStatus();
    renderLibrary();
    renderQa();
    renderMine();
    renderAdmin();
    renderQuality();
    renderDashboard();
    syncHeaderHeight();
  }

  /* ---------- 弹窗 ---------- */
  function modalFor(act, target) {
    if (act === 'view-cite') {
      var c = core.findChunk(state, target.getAttribute('data-chunk'));
      var d = c ? core.findDocument(state, c.docId) : null;
      openModal('切片原文 · ' + esc(c ? c.id : ''), c ?
        ('<p><b>《' + esc(d.title) + '》</b>' + esc(c.chapter) + ' · ' + esc(c.loc) + ' · 版本 v' + c.version +
          (c.review === 'flagged' ? ' <span class="badge warn">待复核</span>' : '') + '</p><p>' + esc(c.text) + '</p>') : '<p>切片不存在。</p>');
      return true;
    }
    if (act === 'open-upload') {
      openModal('上传资料（FR-21，走入库流水线）',
        '<label>资料名称<input id="up-title" placeholder="如：软件工程-第6章-项目管理"></label>' +
        '<label>类型<select id="up-type"><option>课件</option><option>讲义</option><option>教材</option><option>习题</option><option>公告</option></select></label>' +
        '<label>章节<input id="up-chapter" placeholder="如：第 6 章"></label>' +
        '<label>正文内容（演示用文本）<textarea id="up-text" rows="5"></textarea></label>' +
        '<div class="actions"><button data-act="upload-confirm" data-course="' + esc(ui.libCourse) + '">提交并进入流水线</button></div>');
      return true;
    }
    if (act === 'open-review') {
      var pass = target.getAttribute('data-decision') === 'pass';
      openModal(pass ? '审核通过（ST-08）' : '驳回（ST-09）',
        (pass ? '<p>通过后该资料全部切片进入检索与引用范围（AS-04）。</p>' :
          '<label>驳回理由（必填）<textarea id="rc-note" rows="3"></textarea></label>') +
        '<div class="actions"><button data-act="review-submit" data-doc="' + esc(target.getAttribute('data-doc')) + '" data-decision="' + esc(target.getAttribute('data-decision')) + '">确认</button></div>');
      return true;
    }
    if (act === 'open-sample') {
      openModal('语料抽检登记（BR-18，只读统计）',
        '<p>抽检只登记问题，不改变资料/切片状态；低分关注与抽检记录在运营看板只读展示。确需下架请使用「下架（ST-10）」。</p>' +
        '<label>抽检说明（必填，写入审计日志）<textarea id="sample-note" rows="3"></textarea></label>' +
        '<div class="actions"><button data-act="sample-submit" data-chunk="' + esc(target.getAttribute('data-chunk')) + '">提交登记</button></div>');
      return true;
    }
    if (act === 'open-offline') {
      openModal('下架语料（ST-10 / BR-09）',
        '<p>下架立即生效：切片退出检索与引用范围；历史答案引用将标注"片段已下架"。</p>' +
        '<label>下架原因（必填）<textarea id="off-reason" rows="3"></textarea></label>' +
        '<div class="actions"><button data-act="offline-submit" data-doc="' + esc(target.getAttribute('data-doc')) + '">确认下架</button></div>');
      return true;
    }
    if (act === 'open-correction') {
      openModal('提交纠错单（FR-41 / BR-10：答案生成后 7 日内）',
        '<label>错误类型<select id="cor-type"><option value="citation">引用错误</option><option value="content">内容错误</option><option value="wording">表述不清</option></select></label>' +
        '<label>问题说明<textarea id="cor-note" rows="3"></textarea></label>' +
        '<div class="actions"><button data-act="correction-submit">提交纠错</button></div>');
      return true;
    }
    if (act === 'open-review-correction') {
      var accept = target.getAttribute('data-decision') === 'accept';
      openModal(accept ? '采纳纠错并修订切片（ST-19 / BR-12）' : '驳回纠错',
        (accept ?
          '<label>修订后的切片文本（版本号将 +1）<textarea id="rc-newtext" rows="4"></textarea></label>' +
          '<label>处理意见<input id="rc-note" placeholder="如：已核对课件原文并修订"></label>' :
          '<label>驳回理由（必填，学生可见）<textarea id="rc-note" rows="3"></textarea></label>') +
        '<div class="actions"><button data-act="review-correction-submit" data-cid="' + esc(target.getAttribute('data-cid')) + '" data-decision="' + esc(target.getAttribute('data-decision')) + '">确认</button></div>');
      return true;
    }
    if (act === 'open-feedback-new') {
      openModal('提交语料问题反馈（FR-66）',
        '<label>反馈类型<select id="fb-type"><option value="missing">资料缺失</option><option value="dup">内容重复</option><option value="garbled">乱码/格式</option></select></label>' +
        '<label>说明<textarea id="fb-note" rows="3"></textarea></label>' +
        '<div class="actions"><button data-act="feedback-new-submit" data-doc="' + esc(ui.libCourse === 'C001' ? 'D-01' : 'D-11') + '">提交反馈</button></div>');
      return true;
    }
    if (act === 'open-feedback-close') {
      openModal('填写反馈并办结（BR-19：反馈必填、学生可见）',
        '<label>反馈信息（学生可见，必填）<textarea id="fb-text" rows="3"></textarea></label>' +
        '<div class="actions"><button data-act="feedback-close-submit" data-fid="' + esc(target.getAttribute('data-fid')) + '">办结</button></div>');
      return true;
    }
    if (act === 'open-appeal') {
      var okA = target.getAttribute('data-decision') === 'accept';
      openModal(okA ? '申诉成立（BR-17）' : '维持违规',
        '<label>审核意见（必填）<input id="ap-note"></label>' +
        '<div class="actions"><button data-act="appeal-submit" data-vio="' + esc(target.getAttribute('data-vio')) + '" data-decision="' + esc(target.getAttribute('data-decision')) + '">确认</button></div>');
      return true;
    }
    if (act === 'open-abuse') {
      openModal('登记滥用违规（BR-06 教师人工登记）',
        '<label>违规类型<select id="ab-type"><option value="inject">诱导越权（注入）−10</option><option value="abuse_content">不当内容 −10</option><option value="bulk">批量爬取/脚本刷问 −5</option><option value="out_of_scope">越出课程范围 −20</option></select></label>' +
        '<label>说明<input id="ab-note"></label>' +
        '<div class="actions"><button data-act="abuse-submit" data-user="' + esc(target.getAttribute('data-user')) + '">登记</button></div>');
      return true;
    }
    if (act === 'open-restrict') {
      var on = target.getAttribute('data-mode') === 'on';
      openModal(on ? '人工限制提问（BR-20）' : '解除限制（BR-20）',
        '<label>原因（必填，写审计日志）<input id="rs-note"></label>' +
        '<div class="actions"><button data-act="restrict-submit" data-user="' + esc(target.getAttribute('data-user')) + '" data-mode="' + esc(target.getAttribute('data-mode')) + '">确认</button></div>');
      return true;
    }
    if (act === 'open-faq') {
      openModal('新增课程问答集 FAQ（FR-43）',
        '<label>问题<input id="faq-q"></label><label>标准答案<textarea id="faq-a" rows="3"></textarea></label>' +
        '<label>命中关键词（顿号分隔）<input id="faq-kw" placeholder="作业、格式"></label>' +
        '<div class="actions"><button data-act="faq-submit" data-course="' + esc(ui.qaCourse) + '">保存</button></div>');
      return true;
    }
    if (act === 'del-q') {
      openModal('删除提问（BR-13 软删除）', '<p>删除后不再出现在你的历史中，教师端汇总统计不受影响。</p>' +
        '<div class="actions"><button data-act="del-q-submit" data-id="' + esc(target.getAttribute('data-id')) + '">确认删除</button></div>');
      return true;
    }
    if (act === 'open-unhelp') {
      openModal('评价"无帮助"（BR-21：原因必填）',
        '<label>原因<select id="rate-reason-modal"><option value="citation">引用错误</option><option value="content">内容错误</option><option value="incomplete">不完整</option><option value="wording">表述不清</option></select></label>' +
        '<div class="actions"><button data-act="unhelp-submit">提交评价</button></div>');
      return true;
    }
    return false;
  }

  /* ---------- 事件绑定 ---------- */
  function bindControls() {
    document.addEventListener('click', function (evt) {
      var t = evt.target;
      if (!t || !t.getAttribute) { return; }
      var tab = t.getAttribute('data-tab');
      if (tab) { switchTab(tab); return; }
      var uid = t.getAttribute('data-user');
      if (uid && t.closest('.role-switch')) { switchUser(uid); return; }
      var act = t.getAttribute('data-act');
      if (act === 'close-modal' || act === 'mask') { closeModal(); return; }
      if (act && modalFor(act, t)) { return; }
      if (act === 'retry') {
        var r = core.retryDocument(state, ui.user, t.getAttribute('data-doc'));
        toast(r.ok ? '重试成功：' + core.DOC_LABEL[r.document.status] : r.message);
        renderAll(); return;
      }
      if (act === 'upload-confirm') {
        var up = core.uploadDocument(state, ui.user, {
          courseId: t.getAttribute('data-course'), title: el('up-title').value,
          docType: el('up-type').value, chapter: el('up-chapter').value, text: el('up-text').value
        });
        toast(up.ok ? '已上传并进入流水线：' + core.DOC_LABEL[up.document.status] : up.message);
        closeModal(); renderAll(); return;
      }
      if (act === 'review-submit') {
        var dec = t.getAttribute('data-decision');
        var rr = core.reviewDocument(state, ui.user, t.getAttribute('data-doc'), dec === 'pass' ? 'pass' : 'reject', dec === 'pass' ? '' : (el('rc-note') || {}).value);
        toast(rr.ok ? (dec === 'pass' ? '审核通过，切片已进入检索范围（ST-08）' : '已驳回（ST-09）') : rr.message);
        if (rr.ok) { closeModal(); }
        renderAll(); return;
      }
      if (act === 'sample-submit') {
        var sm = core.sampleCheck(state, ui.user, t.getAttribute('data-chunk'), el('sample-note').value);
        toast(sm.ok ? '已登记抽检问题（只读统计，语料状态保持）' : sm.message);
        closeModal(); renderAll(); return;
      }
      if (act === 'offline-submit') {
        var of = core.offlineDocument(state, ui.user, t.getAttribute('data-doc'), el('off-reason').value);
        toast(of.ok ? '已下架（ST-10），审计留痕' : of.message);
        if (of.ok) { closeModal(); }
        renderAll(); return;
      }
      if (act === 'correction-submit') {
        var cr = core.submitCorrection(state, ui.user, ui.lastQid, el('cor-type').value, el('cor-note').value);
        toast(cr.ok ? '纠错单已提交，等待教师处理（BR-10）' : cr.message);
        closeModal(); renderAll(); return;
      }
      if (act === 'review-correction-submit') {
        var dec2 = t.getAttribute('data-decision');
        var rc = core.reviewCorrection(state, ui.user, t.getAttribute('data-cid'), dec2 === 'accept' ? 'accept' : 'reject',
          (el('rc-note') || {}).value || '', dec2 === 'accept' ? (el('rc-newtext') || {}).value : '');
        toast(rc.ok ? (dec2 === 'accept' ? '已采纳并修订切片（版本 +1，BR-12）' : '已驳回并通知学生') : rc.message);
        if (rc.ok) { closeModal(); }
        renderAll(); return;
      }
      if (act === 'feedback-new-submit') {
        var fn = core.submitFeedback(state, ui.user, t.getAttribute('data-doc'), el('fb-type').value, el('fb-note').value);
        toast(fn.ok ? '反馈已提交（FR-66）' : fn.message);
        closeModal(); renderAll(); return;
      }
      if (act === 'feedback-close-submit') {
        var fc = core.closeFeedback(state, ui.user, t.getAttribute('data-fid'), el('fb-text').value);
        toast(fc.ok ? '已办结并通知学生（BR-19）' : fc.message);
        if (fc.ok) { closeModal(); }
        renderAll(); return;
      }
      if (act === 'appeal-submit') {
        var dec3 = t.getAttribute('data-decision');
        var ra = core.reviewAppeal(state, ui.user, t.getAttribute('data-vio'), dec3 === 'accept' ? 'accept' : 'reject', el('ap-note').value);
        toast(ra.ok ? (dec3 === 'accept' ? '申诉成立：违规撤销、信用分恢复（BR-17）' : '维持违规') : ra.message);
        if (ra.ok) { closeModal(); }
        renderAll(); return;
      }
      if (act === 'abuse-submit') {
        var ab = core.registerAbuse(state, ui.user, t.getAttribute('data-user'), el('ab-type').value, el('ab-note').value);
        toast(ab.ok ? '已登记违规并扣分（BR-06）' : ab.message);
        closeModal(); renderAll(); return;
      }
      if (act === 'restrict-submit') {
        var on = t.getAttribute('data-mode') === 'on';
        var rs = core.setRestriction(state, ui.user, t.getAttribute('data-user'), on, el('rs-note').value);
        toast(rs.ok ? (on ? '已限制提问 7 天（BR-20）' : '已解除限制（BR-20）') : rs.message);
        closeModal(); renderAll(); return;
      }
      if (act === 'faq-submit') {
        var kw = (el('faq-kw').value || '').split(/[、,，]/).filter(function (x) { return x.trim(); });
        var fq = core.addFaq(state, ui.user, t.getAttribute('data-course'), el('faq-q').value, el('faq-a').value, kw);
        toast(fq.ok ? 'FAQ 已保存（FR-43）' : fq.message);
        closeModal(); renderAll(); return;
      }
      if (act === 'del-q-submit') {
        var dq = core.deleteQuestion(state, ui.user, t.getAttribute('data-id'));
        toast(dq.ok ? '已删除（软删除，BR-13）' : dq.message);
        closeModal(); renderAll(); return;
      }
      if (act === 'unhelp-submit') {
        var uh = core.rateAnswer(state, ui.user, ui.lastQid, false, el('rate-reason-modal').value);
        toast(uh.ok ? '已评价"无帮助"（BR-21）' : uh.message);
        closeModal(); renderAll(); return;
      }
      if (act === 'view-q') {
        ui.lastQid = t.getAttribute('data-id');
        switchTab('qa');
        renderQaResult();
        return;
      }
    });
    el('btn-advance-hour').addEventListener('click', function () { core.advanceHours(state, 1); renderAll(); });
    el('btn-advance-day').addEventListener('click', function () { core.advanceDays(state, 1); core.dailyQuotaReset(state); renderAll(); });
    el('btn-reset').addEventListener('click', function () {
      state = seed.createSeedState();
      ui.user = 'S2023001'; ui.lastQid = ''; ui.netError = false; ui.autoRefresh = true; ui.countdown = 10;
      renderAll();
      toast('演示数据已重置');
    });
    el('btn-search').addEventListener('click', renderSearch);
    el('btn-upload').addEventListener('click', function () { modalFor('open-upload', el('btn-upload')); });
    el('lib-keyword').addEventListener('input', renderSearch);
    el('filter-doctype').addEventListener('change', renderLibrary);
    el('lib-course').addEventListener('change', function () { ui.libCourse = el('lib-course').value; renderLibrary(); });
    el('btn-ask').addEventListener('click', function () {
      var r = core.ask(state, ui.user, { courseId: el('qa-course').value, question: el('qa-input').value });
      if (!r.ok) {
        toast(r.message + (r.rule ? '（' + r.rule + '）' : ''));
        renderAll();
        return;
      }
      ui.lastQid = r.question.id;
      el('qa-input').value = '';
      el('char-count').textContent = '0/200';
      toast(r.faq ? '命中课程问答集（FR-43），不消耗配额' : (r.refused ? '未找到依据，已拒答并登记（BR-02）' : (r.degraded ? '生成服务暂不可用，已降级返回原文片段（EX-05）' : '回答完成（含引用清单）')));
      renderAll();
    });
    el('qa-input').addEventListener('input', function () {
      el('char-count').textContent = (el('qa-input').value || '').length + '/' + state.params.questionMaxLen;
    });
    el('qa-course').addEventListener('change', function () { ui.qaCourse = el('qa-course').value; renderQa(); });
    el('btn-rate-help').addEventListener('click', function () {
      var r = core.rateAnswer(state, ui.user, ui.lastQid, true);
      toast(r.ok ? '已评价"有帮助"（BR-21/BR-06）' : r.message);
      renderAll();
    });
    el('btn-rate-unhelp').addEventListener('click', function () { modalFor('open-unhelp', el('btn-rate-unhelp')); });
    el('btn-fav').addEventListener('click', function () {
      var r = core.favorite(state, ui.user, ui.lastQid);
      toast(r.ok ? (r.question.favorite ? '已收藏（FR-34）' : '已取消收藏') : r.message);
      renderAll();
    });
    el('btn-correct').addEventListener('click', function () { modalFor('open-correction', el('btn-correct')); });
    el('query-status').addEventListener('change', renderQuery);
    el('query-source').addEventListener('change', renderQuery);
    el('query-keyword').addEventListener('input', renderQuery);
    el('btn-faq-add').addEventListener('click', function () { modalFor('open-faq', el('btn-faq-add')); });
    el('btn-feedback-new').addEventListener('click', function () { modalFor('open-feedback-new', el('btn-feedback-new')); });
    el('dash-course').addEventListener('change', function () { ui.dashCourse = el('dash-course').value; renderDashboard(); });
    el('btn-refresh-now').addEventListener('click', function () { ui.countdown = 10; refreshDashboard(); });
    el('btn-toggle-neterror').addEventListener('click', function () {
      ui.netError = !ui.netError;
      el('btn-toggle-neterror').textContent = '模拟网络异常：' + (ui.netError ? '开' : '关');
      refreshDashboard();
    });
    el('btn-toggle-autorefresh').addEventListener('click', function () {
      ui.autoRefresh = !ui.autoRefresh;
      el('btn-toggle-autorefresh').textContent = ui.autoRefresh ? '暂停自动刷新' : '恢复自动刷新';
      refreshDashboard();
    });
  }

  /* ---------- 启动 ---------- */
  function boot() {
    var loc = window.location || {};
    var m = String(loc.search || '').match(/[?&]u=([^&]+)/);
    if (m && core.findUser(state, decodeURIComponent(m[1]))) { ui.user = decodeURIComponent(m[1]); }
    var h = String(loc.hash || '').replace('#', '');
    if (TABS.indexOf(h) >= 0) { ui.tab = h; }
    /* 单页长文档：6 个部分全部展开，点顶部标签平滑滚动定位（V-11/V-12） */
    TABS.forEach(function (n) { el('view-' + n).hidden = false; });
    bindControls();
    renderAll();
    switchTab(ui.tab);
    window.setInterval(function () {
      if (!ui.autoRefresh) { return; }
      ui.countdown -= 1;
      if (ui.countdown <= 0) { ui.countdown = 10; refreshDashboard(); }
      else if (ui.tab === 'dashboard') { el('countdown-pill').textContent = '倒计时 ' + ui.countdown + 's'; }
    }, 1000);
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
