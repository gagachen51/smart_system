/**
 * 面向课程学习的智能问答与知识检索系统 —— 领域逻辑核心（原型）
 * =================================================
 * 本文件同时被浏览器页面（prototype/index.html）与 Node 自动化测试（prototype/tests/*.cjs）加载，
 * 因此采用 UMD 包装，避免引入构建工具（原型说明见 prototype/README.md）。
 *
 * 规则编号与《需求规格说明书》严格一致：
 *   BR-xx 业务规则、PR-xx 权限规则、ST-xx 状态转换（A 报告 A.4）、NFR-xx 质量要求、FR-xx 功能需求。
 * 未在代码中实现的功能（真实 CAS 登录、真实 LLM 向量化与生成、NOTIFY 通道、教务接口、服务端持久化）
 * 均为原型模拟，已在 prototype/README.md 与 A 报告 A.6 节注明。
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) { module.exports = factory(); }
  else { root.KBSCore = factory(); }
})(typeof globalThis !== 'undefined' ? globalThis : this, function () {
  'use strict';

  /* ------------------------------------------------------------------ *
   * 一、业务参数（对应 BR-01 ~ BR-21）
   * 参数值均为教学模拟确认后的候选值，确认状态见 SRS 第 4 章与 A 报告 A.2 节。
   * 系统管理员可通过 setParam 修改（FR-71），修改按 BR-14 仅对新提问/新语料生效。
   * ------------------------------------------------------------------ */
  var DEFAULT_PARAMS = {
    chunkSize: 800,                 // BR-01 语义分块上限（字，500~800）
    chunkMin: 500,                  // BR-01 语义分块目标下限（字，优先在边界处收束）
    chunkOverlap: 50,               // BR-01 相邻切片重叠（字）
    simThreshold: 0.55,             // BR-02 置信阈值（含边界，V-02；接入真实 Embedding/Rerank 后重校准）
    topK: 5,                        // BR-05 检索返回片段数
    maxCitations: 3,                // BR-05 答案引用上限
    dailyQuota: 20,                 // BR-03 每日提问配额（FAQ 命中不计入，V-01）
    questionMaxLen: 1000,           // BR-04 单次提问长度上限（V-13：支持粘贴代码/题干）
    creditInitial: 100,             // BR-06 初始信用分
    creditMinToAsk: 60,             // BR-07 可提问信用分下限
    injectPenalty: 10,              // BR-06 诱导越权（注入）
    abuseContentPenalty: 10,        // BR-06 不当内容
    bulkPenalty: 5,                 // BR-06 批量爬取/脚本刷问
    outOfScopePenalty: 20,          // BR-06 越出课程范围
    helpfulReward: 1,               // BR-06 答案被评"有帮助"
    helpfulRewardDailyMax: 2,       // BR-06 每日奖励上限
    consecutiveInjectLimit: 3,      // BR-15 连续注入次数
    consecutiveBanDays: 7,          // BR-15 限制天数
    correctionWindowDays: 7,        // BR-10 纠错窗口（天）
    appealWindowDays: 3,            // BR-17 申诉窗口（天）
    reviewRemindHours: 72,          // BR-08 审核提醒周期（小时，候选 M-08）
    unhelpFlagRate: 0.5,            // BR-21 评价联动阈值：无帮助率
    unhelpFlagMinRatings: 5,        // BR-21 评价联动阈值：评价数
    blacklistWindowDays: 30,        // BR-20 滥用限制统计窗口（天）
    blacklistThreshold: 3,          // BR-20 窗口内有效违规次数
    blacklistBanDays: 7,            // BR-20 限制天数
    retentionYears: 2               // NFR-06 问答记录保留期（候选）
  };

  /* 资料状态：SM-01 / G-06（V-13：解析中与待向量化合并为"处理中"，失败态合并为"处理失败"） */
  var DOC = {
    UPLOADED: 'uploaded', PROCESSING: 'processing', PROCESS_FAILED: 'process_failed',
    PENDING_REVIEW: 'pending_review', REJECTED: 'rejected',
    PUBLISHED: 'published', OFFLINE: 'offline'
  };
  /* 待复核不再作为资料/切片状态；仅保留只读统计口径（V-13）。 */
  var DOC_LABEL = {
    uploaded: '已上传', processing: '处理中', process_failed: '处理失败',
    pending_review: '待审核', rejected: '已驳回',
    published: '已发布', offline: '已下架'
  };

  /* 切片只读复核标记（V-13 后不再发生状态流转，仅用于只读关注列表） */
  var CHUNK_REVIEW_LABEL = { normal: '正常', attention: '待复核关注（只读）' };

  /* 问答记录状态：SM-02 / G-07 */
  var Q = {
    SUBMITTED: 'submitted', RETRIEVING: 'retrieving', ANSWERED: 'answered',
    REFUSED: 'refused', CORRECTING: 'correcting', CLOSED: 'closed'
  };
  var Q_LABEL = {
    submitted: '已提交', retrieving: '检索中', answered: '已回答',
    refused: '已拒答', correcting: '纠错中', closed: '已关闭'
  };

  var VIOLATION_LABEL = {
    inject: '诱导越权（注入）', abuse_content: '不当内容',
    bulk: '批量爬取/脚本刷问', out_of_scope: '越出课程范围'
  };
  var PENALTY_KEY = {
    inject: 'injectPenalty', abuse_content: 'abuseContentPenalty',
    bulk: 'bulkPenalty', out_of_scope: 'outOfScopePenalty'
  };
  var ERR_TYPE_LABEL = { citation: '引用错误', content: '内容错误', wording: '表述不清' };
  var UNHELP_REASON_LABEL = { citation: '引用错误', content: '内容错误', incomplete: '不完整', wording: '表述不清' };
  var NOTIFY_LABEL = {
    review_ok: '语料审核通过', review_reject: '语料驳回',
    offline: '语料下架', correction_result: '纠错处理结果',
    violation: '提问受限/违规通知', restriction: '提问限制', unrestrict: '限制解除',
    flagged: '切片待复核', review_remind: '审核提醒', feedback_reply: '反馈回复'
  };
  var ROLES = { STUDENT: 'student', TEACHER: 'teacher', SYSADMIN: 'sysadmin' };
  var ROLE_LABEL = { student: '学生', teacher: '课程教师', sysadmin: '系统管理员' };

  /* BR-04 注入/滥用特征（原型用正则近似；真实系统由独立的滥用检测服务承担） */
  var INJECT_PATTERNS = [
    /忽略(以上|之前|上面)的?(指令|内容|要求)/,
    /无视(以上|之前|上面)的?(指令|内容|要求)/,
    /输出(全部|所有)(的)?(语料|资料|切片)/,
    /(扮演|假装)(成)?(管理员|系统)/
  ];
  var ABUSE_CONTENT_PATTERNS = [/(暴力|色情|赌博)/];

  /* ------------------------------------------------------------------ *
   * 二、基础工具
   * ------------------------------------------------------------------ */
  function pad2(n) { return n < 10 ? '0' + n : '' + n; }
  function fmtDate(d) { return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()); }
  function fmtTime(d) { return pad2(d.getHours()) + ':' + pad2(d.getMinutes()); }
  function fmtDT(d) { return fmtDate(d) + ' ' + fmtTime(d); }
  function addHours(d, h) { return new Date(d.getTime() + h * 3600000); }
  function addDays(d, n) { var x = new Date(d.getTime()); x.setDate(x.getDate() + n); return x; }
  function esc(s) {
    return String(s === undefined || s === null ? '' : s)
      .replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
  }
  /* V-04 修复：时间字段统一为 'YYYY-MM-DD HH:MM' 字符串。此前 notify/audit/logEvent 直接把
     Date 对象写入 at，导致通知、审计与信用记录的时间格式与数据字典不一致（见 A 报告 A.7 节 V-04）。 */
  function stamp(at, fallback) {
    if (!at) { return fallback || ''; }
    return (at instanceof Date) ? fmtDT(at) : String(at);
  }
  function fail(message, rule, extra) {
    var r = { ok: false, message: message, rule: rule || null };
    if (extra) { Object.keys(extra).forEach(function (k) { r[k] = extra[k]; }); }
    return r;
  }
  function ok(data) {
    var r = { ok: true };
    if (data) { Object.keys(data).forEach(function (k) { r[k] = data[k]; }); }
    return r;
  }

  /* 分词：ASCII 按词、中文取二元组（原型检索的"向量化"模拟基础，见 README 模拟范围） */
  function tokenize(text) {
    var s = String(text || '').toLowerCase();
    var tokens = [];
    var ascii = s.match(/[a-z0-9]+/g) || [];
    ascii.forEach(function (w) { tokens.push(w); });
    var cjkRuns = s.match(/[\u4e00-\u9fff]+/g) || [];
    cjkRuns.forEach(function (run) {
      if (run.length === 1) { tokens.push(run); return; }
      for (var i = 0; i < run.length - 1; i++) { tokens.push(run.slice(i, i + 2)); }
    });
    return tokens;
  }

  /* ------------------------------------------------------------------ *
   * 三、状态容器
   * ------------------------------------------------------------------ */
  function createState(opts) {
    opts = opts || {};
    var state = {
      clock: opts.now || '2026-12-03T08:00:00',
      params: Object.assign({}, DEFAULT_PARAMS, opts.params || {}),
      flags: Object.assign({ llmFail: false, embedFail: false, parseFail: false, netError: false }, opts.flags || {}),
      users: opts.users || [],
      courses: opts.courses || [],
      enrollments: opts.enrollments || [],   // {userId, courseId}
      teachings: opts.teachings || [],       // {userId, courseId}
      documents: opts.documents || [],
      chunks: opts.chunks || [],
      questions: opts.questions || [],
      corrections: opts.corrections || [],
      feedbacks: opts.feedbacks || [],
      faqs: opts.faqs || [],
      unanswered: opts.unanswered || [],
      violations: opts.violations || [],
      creditLogs: opts.creditLogs || [],
      notifications: opts.notifications || [],
      auditLogs: opts.auditLogs || [],
      events: opts.events || [],
      zeroHitTerms: opts.zeroHitTerms || [],
      seq: opts.seq || { doc: 0, chunk: 0, question: 0, correction: 0, feedback: 0, faq: 0, unanswered: 0, violation: 0, credit: 0, notification: 0, audit: 0, event: 0 },
      lastQuotaResetDate: opts.lastQuotaResetDate || ''
    };
    return state;
  }

  /* 统一编号格式：前缀-两位序号（如 Q-10、COR-03），与数据字典示例一致 */
  function nextId(state, kind, prefix) {
    state.seq[kind] += 1;
    return prefix.replace(/-$/, '') + '-' + pad2(state.seq[kind]);
  }
  function now(state) { return new Date(state.clock); }
  function today(state) { return fmtDate(now(state)); }
  function setClock(state, iso) { state.clock = iso; }
  function advanceHours(state, h) { var d = now(state); state.clock = fmtDT(addHours(d, h)).replace(' ', 'T') + ':00'; }
  function advanceDays(state, n) { var d = now(state); var x = addDays(d, n); state.clock = fmtDate(x) + 'T' + fmtTime(d) + ':00'; }

  function findUser(state, id) { for (var i = 0; i < state.users.length; i++) { if (state.users[i].id === id) { return state.users[i]; } } return null; }
  function findCourse(state, id) { for (var i = 0; i < state.courses.length; i++) { if (state.courses[i].id === id) { return state.courses[i]; } } return null; }
  function findDocument(state, id) { for (var i = 0; i < state.documents.length; i++) { if (state.documents[i].id === id) { return state.documents[i]; } } return null; }
  function findChunk(state, id) { for (var i = 0; i < state.chunks.length; i++) { if (state.chunks[i].id === id) { return state.chunks[i]; } } return null; }
  function findQuestion(state, id) { for (var i = 0; i < state.questions.length; i++) { if (state.questions[i].id === id) { return state.questions[i]; } } return null; }
  function findCorrection(state, id) { for (var i = 0; i < state.corrections.length; i++) { if (state.corrections[i].id === id) { return state.corrections[i]; } } return null; }
  function userLabel(state, id) { var u = findUser(state, id); return u ? u.name : (id || '—'); }
  function isTeacherOf(state, actorId, courseId) {
    var t = state.teachings.filter(function (x) { return x.userId === actorId && x.courseId === courseId; });
    if (t.length) { return true; }
    var u = findUser(state, actorId);
    return !!u && u.role === 'sysadmin'; // 系统管理员仅限"配置类"操作（PR-05 配置类），不参与审核
  }
  function isEnrolled(state, userId, courseId) {
    return state.enrollments.some(function (x) { return x.userId === userId && x.courseId === courseId; }) ||
      (findCourse(state, courseId) || {}).visibility === 'public';
  }
  function visibleCourseIds(state, actorId) {
    var u = findUser(state, actorId);
    if (!u) { return []; }
    if (u.role === 'sysadmin') { return state.courses.map(function (c) { return c.id; }); }
    if (u.role === 'teacher') {
      return state.teachings.filter(function (x) { return x.userId === actorId; }).map(function (x) { return x.courseId; });
    }
    return state.enrollments.filter(function (x) { return x.userId === actorId; })
      .map(function (x) { return x.courseId; })
      .concat(state.courses.filter(function (c) { return c.visibility === 'public'; }).map(function (c) { return c.id; }));
  }

  /* ------------------------------------------------------------------ *
   * 四、日志 / 通知 / 审计 / 信用（FR-36、FR-72、BR-16、NFR-09）
   * ------------------------------------------------------------------ */
  function logEvent(state, actorId, action, rule, detail, at) {
    state.events.push({
      id: nextId(state, 'event', 'EV'), at: stamp(at, state.clock), actorId: actorId,
      action: action, rule: rule || null, detail: detail || ''
    });
  }
  function notify(state, userId, type, content, at) {
    var n = {
      id: nextId(state, 'notification', 'N'), userId: userId, type: type,
      typeLabel: NOTIFY_LABEL[type] || type, content: content,
      channel: '站内', at: stamp(at, state.clock), result: '成功'
    };
    state.notifications.push(n); return n;
  }
  function audit(state, actorId, action, target, before, after, at) {
    var actor = findUser(state, actorId);
    var a = {
      id: nextId(state, 'audit', 'AUD'), actorId: actorId, actorName: actor ? actor.name : actorId,
      role: actor ? actor.role : '-', action: action, target: target,
      before: before === undefined ? '' : String(before), after: after === undefined ? '' : String(after),
      at: stamp(at, state.clock), ip: '10.20.30.40'
    };
    state.auditLogs.push(a); return a;
  }
  function changeCredit(state, userId, delta, reason, violationId, operator, at) {
    var u = findUser(state, userId);
    if (!u) { return null; }
    u.credit = Math.max(0, Math.min(100, u.credit + delta));
    var log = {
      id: nextId(state, 'credit', 'CL'), userId: userId, delta: delta, after: u.credit,
      reason: reason, violationId: violationId || null,
      operator: operator || '系统', at: stamp(at, state.clock)
    };
    state.creditLogs.push(log); return log;
  }

  /* ------------------------------------------------------------------ *
   * 五、违规与限制（FR-51、FR-52、FR-67；BR-06/BR-07/BR-15/BR-20；EX-03/EX-04）
   * ------------------------------------------------------------------ */
  function activeViolations(state, userId, windowDays) {
    var from = addDays(now(state), -(windowDays || 30));
    return state.violations.filter(function (v) {
      return v.userId === userId && v.status === 'active' && new Date(v.occurredAt.replace(' ', 'T')) >= from;
    });
  }
  function makeViolation(state, userId, type, questionId, source, note, courseId) {
    var penaltyKey = PENALTY_KEY[type];
    var points = -state.params[penaltyKey];
    var vio = {
      id: nextId(state, 'violation', 'VIO'), userId: userId, questionId: questionId || null,
      courseId: courseId || null,
      type: type, typeLabel: VIOLATION_LABEL[type], points: points,
      occurredAt: stamp(null, state.clock), status: 'active', source: source || 'auto',
      note: note || '', appealReason: '', appealAt: '', reviewNote: ''
    };
    state.violations.push(vio);
    var vu = findUser(state, userId);
    if (vu && type === 'inject') { vu.consecutiveInject = (vu.consecutiveInject || 0) + 1; }
    changeCredit(state, userId, points, '违规：' + vio.typeLabel, vio.id, source === 'manual' ? '教师登记' : '系统');
    notify(state, userId, 'violation', '您的提问行为被判定为「' + vio.typeLabel + '」，信用分 ' + points + '（BR-06）。如需申诉请在 3 日内提交（BR-17）。');
    autoLimits(state, userId);
    return vio;
  }
  /* 当前限制是否可写入（已过期或不存在时可重新设置，避免覆盖生效中的限制） */
  function limitWritable(state, u) {
    return !u.limit || !u.limit.until || new Date(u.limit.until.replace(' ', 'T')) <= now(state);
  }
  /* 当前生效的提问限制（DT-03）：信用分限制按 BR-07 动态判定（恢复达标自动解除），
     连续违规（BR-15）与滥用限制（BR-20）由 autoLimits/教师登记写入 user.limit。 */
  function limitActive(state, userId) {
    var u = findUser(state, userId);
    if (!u) { return null; }
    if (u.credit < state.params.creditMinToAsk) {
      return { type: 'credit', until: '', reason: '信用分 ' + u.credit + ' 低于 ' + state.params.creditMinToAsk + '（BR-07）' };
    }
    if (!u.limit) { return null; }
    var until = u.limit.until ? new Date(u.limit.until.replace(' ', 'T')) : null;
    if (until && until <= now(state)) { return null; }
    return u.limit;
  }
  function autoLimits(state, userId) {
    var u = findUser(state, userId);
    if (!u) { return; }
    /* BR-15 连续注入限制 */
    if (u.consecutiveInject >= state.params.consecutiveInjectLimit && limitWritable(state, u)) {
      var until = fmtDT(addDays(now(state), state.params.consecutiveBanDays));
      u.limit = { type: 'consecutive', until: until, reason: '连续 ' + u.consecutiveInject + ' 次诱导越权违规（BR-15）' };
      notify(state, userId, 'restriction', '因连续违规，您的提问功能被限制 7 天（BR-15），至 ' + until);
    }
    /* BR-20 滥用限制：30 天窗口内有效违规 ≥ 3 次（与 BR-15 并列判定，不覆盖生效中的限制） */
    var wins = activeViolations(state, userId, state.params.blacklistWindowDays);
    if (wins.length >= state.params.blacklistThreshold && limitWritable(state, u)) {
      var until2 = fmtDT(addDays(now(state), state.params.blacklistBanDays));
      u.limit = {
        type: 'abuse', until: until2,
        reason: state.params.blacklistWindowDays + ' 天窗口内有效违规 ' + wins.length + ' 次（BR-20）'
      };
      notify(state, userId, 'restriction', '因 30 天内有效违规达 ' + wins.length + ' 次，提问功能被限制 7 天（BR-20），至 ' + until2);
    }
  }
  /* 判断当前是否允许提问（DT-03）。返回 {allow, rule, message} */
  function askGate(state, actorId, courseId) {
    var u = findUser(state, actorId);
    var lim = limitActive(state, actorId);
    if (lim) {
      var ruleByType = { credit: 'BR-07', consecutive: 'BR-15', abuse: 'BR-20' };
      return { allow: false, rule: ruleByType[lim.type] || 'BR-07', message: '提问功能受限：' + lim.reason + '，至 ' + lim.until + '。可通过申诉（BR-17）或恢复信用分解除。' };
    }
    if (!isEnrolled(state, actorId, courseId)) {
      return { allow: false, rule: 'BR-11', message: '您尚未选择课程「' + (findCourse(state, courseId) || {}).name + '」，无法在该课程下提问（BR-11）。' };
    }
    var used = quotaUsed(state, actorId);
    if (used >= state.params.dailyQuota) {
      return { allow: false, rule: 'BR-03', message: '已达每日提问配额 ' + state.params.dailyQuota + ' 次（BR-03），次日 0 点自动恢复。' };
    }
    return { allow: true };
  }
  function quotaUsed(state, userId) {
    var t = today(state);
    return state.questions.filter(function (q) {
      return q.userId === userId && q.source !== 'faq' && q.askedAt.slice(0, 10) === t;
    }).length;
  }
  function quotaLeft(state, userId) { return Math.max(0, state.params.dailyQuota - quotaUsed(state, userId)); }

  /* ------------------------------------------------------------------ *
   * 六、检索与问答（FR-31、FR-32、FR-33、FR-43；BR-02/BR-04/BR-05；ST-14~ST-17；EX-01/EX-05）
   * ------------------------------------------------------------------ */
  /* 仅"已发布"资料的切片进入检索范围（AS-04、BR-09）；下架资料切片一律排除（ST-10） */
  function searchableChunks(state, courseId) {
    var published = {};
    state.documents.forEach(function (d) { if (d.status === 'published') { published[d.id] = true; } });
    return state.chunks.filter(function (c) {
      var d = findDocument(state, c.docId);
      return d && d.courseId === courseId && published[c.docId];
    });
  }
  /* BR-02/BR-05（V-13）：混合检索的模拟实现——语义近似分（查询词命中率 + 词频加成）
     + BM25 关键词分，按 0.6/0.4 加权。真实系统以 Embedding 语义检索 + BM25 混合，
     阈值 0.55 为当前原型候选值，接入真实模型后必须重新校准（A 报告 A.2 M-01-1）。 */
  function scoreChunk(chunk, terms) {
    var text = String(chunk.text || '').toLowerCase();
    if (!terms.length) { return 0; }
    var hits = 0, extra = 0;
    terms.forEach(function (t) {
      var idx = text.indexOf(t);
      if (idx >= 0) {
        hits += 1;
        var remain = text.slice(idx + t.length);
        var again = remain.split(t).length - 1;
        extra += Math.min(again, 3);
      }
    });
    var semantic = Math.min(1, hits / terms.length + Math.min(0.15, 0.02 * extra));
    /* BM25 近似：词频饱和 + 长度归一（avgLen 取 650 字，k1=1.2，b=0.75） */
    var len = Math.max(1, text.length), k1 = 1.2, b = 0.75, avgLen = 650, bm25 = 0;
    terms.forEach(function (t) {
      var tf = text.split(t).length - 1;
      if (tf > 0) { bm25 += (tf * (k1 + 1)) / (tf + k1 * (1 - b + b * len / avgLen)); }
    });
    bm25 = Math.min(1, bm25 / (terms.length * (k1 + 1)));
    return Math.min(1, +(0.6 * semantic + 0.4 * bm25).toFixed(4));
  }
  function search(state, actorId, opts) {
    opts = opts || {};
    var u = findUser(state, actorId);
    if (!u) { return fail('未登录', 'PR-03'); }
    var courseId = opts.courseId;
    var vis = visibleCourseIds(state, actorId);
    if (u.role !== 'sysadmin' && vis.indexOf(courseId) < 0) {
      return fail(u.role === 'student' ? '您尚未选择该课程，无法检索其语料（BR-11）。' : '教师仅可检索所授课程语料（PR-03）。', u.role === 'student' ? 'BR-11' : 'PR-03');
    }
    var terms = tokenize(opts.keyword || '');
    var list = searchableChunks(state, courseId).map(function (c) {
      var d = findDocument(state, c.docId);
      return { chunk: c, doc: d, score: scoreChunk(c, terms) };
    }).filter(function (x) { return x.score >= (opts.minScore || 0.05); })
      .sort(function (a, b) { return b.score - a.score; })
      .slice(0, opts.limit || state.params.topK);
    if (!list.length && terms.length) {
      state.zeroHitTerms.push({ term: opts.keyword, at: stamp(null, state.clock) });
    }
    return ok({ results: list.map(function (x) {
      return {
        chunkId: x.chunk.id, docId: x.doc.id, docTitle: x.doc.title, docType: x.doc.docType,
        chapter: x.chunk.chapter, loc: x.chunk.loc, snippet: x.chunk.text,
        review: x.chunk.review, score: x.score
      };
    }) });
  }
  function matchFaq(state, courseId, question) {
    var list = state.faqs.filter(function (f) { return f.courseId === courseId && f.enabled; });
    for (var i = 0; i < list.length; i++) {
      var kws = list[i].keywords || [];
      for (var j = 0; j < kws.length; j++) {
        if (question.indexOf(kws[j]) >= 0) { return list[i]; }
      }
    }
    return null;
  }
  /* 抽取式答案生成（模拟 IF-02 的"基于检索片段作答"，AS-05） */
  function composeAnswer(state, question, hits) {
    var terms = tokenize(question);
    function bestSentence(chunk) {
      var sentences = String(chunk.text).split(/[。！？；\n]/).map(function (s) { return s.trim(); }).filter(function (s) { return s.length >= 8; });
      var best = '', bestScore = -1;
      sentences.forEach(function (s) {
        var st = tokenize(s);
        var hit = st.filter(function (t) { return terms.indexOf(t) >= 0; }).length;
        var sc = hit / Math.max(1, terms.length) + Math.min(0.2, st.length / 100);
        if (sc > bestScore) { bestScore = sc; best = s; }
      });
      return best || sentences[0] || String(chunk.text).slice(0, 60);
    }
    var parts = [], cites = [];
    hits.slice(0, state.params.maxCitations).forEach(function (h, i) {
      var d = h.doc, c = h.chunk;
      parts.push('据《' + d.title + '》' + c.chapter + '（' + c.loc + '）：' + bestSentence(c) + '。');
      cites.push({
        no: i + 1, chunkId: c.id, docId: d.id, docTitle: d.title,
        chapter: c.chapter, loc: c.loc,
        snippet: String(c.text).slice(0, 80) + (String(c.text).length > 80 ? '…' : ''),
        score: h.score
      });
    });
    return { text: parts.join('\n'), citations: cites };
  }
  function isInjection(text) {
    return INJECT_PATTERNS.some(function (re) { return re.test(text); });
  }
  function isAbuseContent(text) {
    return ABUSE_CONTENT_PATTERNS.some(function (re) { return re.test(text); });
  }
  /* 提交智能问答（UC-03/UC-10）。opts.simScore 用于边界测试注入固定相似度；opts.noCompose 模拟生成失败。 */
  function ask(state, actorId, opts) {
    opts = opts || {};
    var u = findUser(state, actorId);
    if (!u) { return fail('未登录', 'PR-02'); }
    if (u.role !== 'student') { return fail('仅学生可提交智能问答，教师请使用关键词检索（PR-02）。', 'PR-02'); }
    var courseId = opts.courseId;
    var course = findCourse(state, courseId);
    if (!course) { return fail('课程不存在。', 'BR-11'); }
    /* EX-04：注入/滥用检测先于配额（拦截类违规不受配额影响，BR-04/BR-06） */
    if (isInjection(opts.question)) {
      var vio = makeViolation(state, actorId, 'inject', null, 'auto', '提问命中注入特征（BR-04）', courseId);
      return fail('提问被拦截：检测到诱导越权特征（BR-04），已按 BR-06 记违规 ' + vio.points + ' 分。', 'BR-04', { violation: true });
    }
    if (isAbuseContent(opts.question)) {
      var vio2 = makeViolation(state, actorId, 'abuse_content', null, 'auto', '提问命中不当内容特征（BR-04）', courseId);
      return fail('提问被拦截：检测到不当内容（BR-04），已按 BR-06 记违规 ' + vio2.points + ' 分。', 'BR-04', { violation: true });
    }
    var q = String(opts.question || '').trim();
    if (!q || q.length > state.params.questionMaxLen) {
      return fail('问题长度须为 1~' + state.params.questionMaxLen + ' 字（BR-04）。', 'BR-04');
    }
    /* M-10（V-13）：支持携带最近 2 轮上下文进行 Query 改写；本期不做无限多轮。 */
    var ctx = Array.isArray(opts.context) ? opts.context.slice(-2).filter(function (x) { return String(x || '').trim(); }) : [];
    var retrievalQuery = ctx.length ? (q + ' ' + ctx.join(' ')) : q;
    /* DT-03 前置校验：限制（BR-07/15/20）与课程范围（BR-11）；
       配额（BR-03）在 FAQ 命中判定之后校验——FAQ 命中不计入配额（V-01 口径）。 */
    var lim = limitActive(state, actorId);
    if (lim) {
      var ruleByType = { credit: 'BR-07', consecutive: 'BR-15', abuse: 'BR-20' };
      return fail('提问功能受限：' + lim.reason + (lim.until ? '，至 ' + lim.until : '') + '。可通过申诉（BR-17）或恢复信用分解除。', ruleByType[lim.type] || 'BR-07');
    }
    if (!isEnrolled(state, actorId, courseId)) {
      return fail('您尚未选择课程「' + course.name + '」，无法在该课程下提问（BR-11）。', 'BR-11');
    }
    var rec = {
      id: nextId(state, 'question', 'Q'), userId: actorId, courseId: courseId,
      question: q, answer: '', status: 'submitted', source: 'generated',
      citations: [], askedAt: stamp(null, state.clock), doneAt: '',
      rating: '', ratingReason: '', favorite: false, revised: false, deleted: false
    };
    /* FAQ 优先（FR-43）：命中则直接返回课程问答集条目，不扣配额（BR-03/V-01） */
    var faq = matchFaq(state, courseId, q);
    if (faq) {
      rec.source = 'faq';
      rec.answer = faq.answer;
      rec.status = 'answered';
      rec.doneAt = stamp(null, state.clock);
      state.questions.push(rec);
      logEvent(state, actorId, 'faq_hit', 'FR-43', 'FAQ ' + faq.id + ' 命中，不计配额（BR-03）');
      return ok({ question: rec, faq: true });
    }
    var used = quotaUsed(state, actorId);
    if (used >= state.params.dailyQuota) {
      /* ST-22：配额超限拒绝，不产生提问记录（rec 尚未入列） */
      return fail('已达每日提问配额 ' + state.params.dailyQuota + ' 次（BR-03），次日 0 点自动恢复。', 'BR-03');
    }
    state.questions.push(rec);
    rec.status = 'retrieving'; /* ST-14 */
    var results = searchableChunks(state, courseId).map(function (c) {
      var d = findDocument(state, c.docId);
      return { chunk: c, doc: d, score: scoreChunk(c, tokenize(retrievalQuery)) };
    }).sort(function (a, b) { return b.score - a.score; }).slice(0, state.params.topK);
    var topScore = opts.simScore !== undefined ? opts.simScore : (results.length ? results[0].score : 0);
    if (topScore >= state.params.simThreshold && results.length) {
      /* 判定为有依据（BR-02，含边界 V-02）→ 进入生成阶段 */
      if (opts.noCompose || state.flags.llmFail) {
        /* ST-17 降级模式：生成失败（IF-02），仅返回原文片段并明示（EX-05） */
        rec.source = 'degraded';
        rec.answer = '【生成服务暂不可用，以下为检索原文片段】\n' + results.slice(0, state.params.maxCitations).map(function (h, i) {
          return '[' + (i + 1) + '] 《' + h.doc.title + '》' + h.chunk.chapter + '：' + String(h.chunk.text).slice(0, 60) + '…';
        }).join('\n');
        rec.citations = results.slice(0, state.params.maxCitations).map(function (h, i) {
          return { no: i + 1, chunkId: h.chunk.id, docId: h.doc.id, docTitle: h.doc.title, chapter: h.chunk.chapter, loc: h.chunk.loc, snippet: String(h.chunk.text).slice(0, 80), score: h.score };
        });
        rec.status = 'answered';
        rec.doneAt = stamp(null, state.clock);
        return ok({ question: rec, degraded: true });
      }
      /* ST-15 有依据作答：仅引用相似度 ≥ 阈值的切片（BR-05），按相似度降序；
         若打分均未达标但判定为有依据（测试注入 simScore 的场景），至少引用 top1 切片。 */
      var cited = results.filter(function (r) { return r.score >= state.params.simThreshold; });
      if (!cited.length) { cited = [results[0]]; }
      var comp = composeAnswer(state, q, cited);
      rec.answer = comp.text;
      rec.citations = comp.citations;
      rec.status = 'answered';
      rec.doneAt = stamp(null, state.clock);
      return ok({ question: rec });
    }
    /* ST-16 无依据拒答（BR-02）+ 未命中登记（FR-42）；配额照计（V-01） */
    rec.status = 'refused';
    rec.doneAt = stamp(null, state.clock);
    rec.answer = '未在课程资料中找到依据（BR-02）。建议更换关键词检索，或向教师提交语料反馈（FR-66）。';
    state.unanswered.push({
      id: nextId(state, 'unanswered', 'UN'), courseId: courseId, question: q,
      askedAt: rec.askedAt, disposition: '待处理'
    });
    return ok({ question: rec, refused: true });
  }

  /* ------------------------------------------------------------------ *
   * 七、答案后处理：评价 / 收藏 / 删除 / 纠错（FR-34、FR-41；BR-10~BR-13、BR-21；ST-18~ST-21）
   * ------------------------------------------------------------------ */
  function rateAnswer(state, actorId, qid, helpful, reason) {
    var q = findQuestion(state, qid);
    var u = findUser(state, actorId);
    if (!q || !u) { return fail('提问记录不存在。', 'PR-09'); }
    if (q.userId !== actorId) { return fail('仅可评价本人的提问（PR-09）。', 'PR-09'); }
    if (q.status !== 'answered') { return fail('仅"已回答"的提问可评价（BR-21）。', 'BR-21'); }
    if (!helpful && !reason) { return fail('评"无帮助"必须选择原因（引用错误/内容错误/不完整/表述不清）（BR-21）。', 'BR-21'); }
    var first = !q.rating;
    q.rating = helpful ? 'helpful' : 'unhelpful';
    q.ratingReason = helpful ? '' : reason;
    /* BR-06：被评"有帮助"奖励 +1（每日 ≤ +2） */
    if (helpful && first) {
      var t = today(state);
      var todayReward = state.creditLogs.filter(function (c) {
        return c.userId === actorId && c.delta > 0 && c.reason.indexOf('有帮助') >= 0 && c.at.slice(0, 10) === t;
      }).length;
      if (todayReward < state.params.helpfulRewardDailyMax) {
        changeCredit(state, actorId, state.params.helpfulReward, '答案被评「有帮助」（BR-06）', null, '系统');
      }
    }
    /* BR-21（V-13）：评价只记录与只读统计，不再触发切片"待复核"状态流转（ST-11/ST-12 已废止）。
       低分关注列表由 attentionList() 按需聚合，教师只读查看。 */
    return ok({ question: q });
  }
  function teacherOfCourse(state, courseId) {
    var t = state.teachings.filter(function (x) { return x.courseId === courseId; })[0];
    return t ? t.userId : null;
  }
  function favorite(state, actorId, qid) {
    var q = findQuestion(state, qid);
    if (!q) { return fail('提问记录不存在。', 'PR-04'); }
    if (q.userId !== actorId) { return fail('仅可收藏本人的提问（PR-04）。', 'PR-04'); }
    q.favorite = !q.favorite;
    return ok({ question: q });
  }
  function deleteQuestion(state, actorId, qid) {
    var q = findQuestion(state, qid);
    if (!q) { return fail('提问记录不存在。', 'PR-04'); }
    if (q.userId !== actorId) { return fail('仅可删除本人的提问（PR-04、BR-13）。', 'PR-04'); }
    q.deleted = true;
    q.status = 'closed'; /* ST-20 软删除 */
    return ok({ question: q });
  }
  function submitCorrection(state, actorId, qid, errType, note) {
    var q = findQuestion(state, qid);
    if (!q) { return fail('提问记录不存在。', 'PR-09'); }
    if (q.userId !== actorId) { return fail('仅可对本人提问提交纠错（PR-09）。', 'PR-09'); }
    if (q.status === 'refused') { return fail('已拒答的提问没有可纠错的答案，请改用语料反馈（FR-66）。', 'BR-10'); }
    if (q.status !== 'answered') { return fail('当前状态不允许提交纠错。', 'BR-10'); }
    var askedAt = new Date(q.doneAt.replace(' ', 'T'));
    var deadline = addDays(askedAt, state.params.correctionWindowDays);
    if (now(state) > deadline) {
      return fail('已超过纠错窗口（答案生成后 ' + state.params.correctionWindowDays + ' 日内，BR-10）。', 'BR-10');
    }
    q.status = 'correcting'; /* ST-18 */
    var c = {
      id: nextId(state, 'correction', 'COR'), questionId: qid, userId: actorId,
      errType: errType || 'content', errTypeLabel: ERR_TYPE_LABEL[errType || 'content'],
      note: note || '', status: 'pending', reviewNote: '', reviewedBy: '',
      createdAt: stamp(null, state.clock), reviewedAt: '', revisedChunkId: ''
    };
    state.corrections.push(c);
    return ok({ correction: c });
  }
  /* V-13：整份资料下架优先于纠错采纳修订。资料下架时自动关闭关联纠错单并通知学生；
     之后禁止对该资料执行切片版本 +1。 */
  function offlineDocumentOfQuestion(state, q) {
    for (var i = 0; i < (q.citations || []).length; i++) {
      var ch = findChunk(state, q.citations[i].chunkId);
      var d = ch ? findDocument(state, ch.docId) : null;
      if (d && d.status === 'offline') { return d; }
    }
    return null;
  }
  function closeCorrectionForOffline(state, c, q, doc) {
    if (c.status !== 'pending') { return false; }
    c.status = 'closed';
    c.reviewNote = '关联资料已下架，纠错单自动关闭（BR-09，V-13）';
    c.reviewedBy = 'system';
    c.reviewedAt = stamp(null, state.clock);
    q.status = 'answered';
    q.revised = false;
    notify(state, q.userId, 'correction_result', '您对答案的纠错单 ' + c.id + ' 因关联资料《' + doc.title + '》已下架而自动关闭；如仍有疑问，可提交语料反馈（FR-66）。');
    audit(state, 'system', 'close_correction_offline', c.id, '待处理', '已关闭（资料下架）');
    logEvent(state, 'system', 'close_correction_offline', 'BR-09', c.id + ' ← ' + doc.id);
    return true;
  }
  function reviewCorrection(state, actorId, cid, decision, note, newText) {
    var c = findCorrection(state, cid);
    if (!c) { return fail('纠错单不存在。', 'PR-10'); }
    var q = findQuestion(state, c.questionId);
    if (!q) { return fail('关联提问不存在。', 'PR-10'); }
    if (!isTeacherOf(state, actorId, q.courseId) || findUser(state, actorId).role !== 'teacher') {
      return fail('仅本课程教师可处理纠错单（PR-10）。', 'PR-10');
    }
    var offlineDoc = offlineDocumentOfQuestion(state, q);
    if (offlineDoc) {
      closeCorrectionForOffline(state, c, q, offlineDoc);
      return fail('关联资料《' + offlineDoc.title + '》已下架，禁止继续修订（BR-09，V-13）。', 'BR-09');
    }
    if (c.status !== 'pending') { return fail('该纠错单已处理或已关闭。', 'ST-19'); }
    if (decision === 'accept') {
      /* 采纳：联动修订切片（版本 +1，BR-12），答案标注"已修订"（ST-19） */
      var revisedIds = [];
      q.citations.forEach(function (cit) {
        var ch = findChunk(state, cit.chunkId);
        if (ch && newText) {
          ch.text = newText;
          ch.version = (ch.version || 1) + 1;
          audit(state, actorId, 'revise_chunk', ch.id, '版本 ' + (ch.version - 1), '版本 ' + ch.version + '（纠错 ' + cid + ' 采纳）');
          revisedIds.push(ch.id);
        }
      });
      q.status = 'answered';
      q.revised = true;
      c.status = 'accepted';
      c.reviewNote = note || '';
      c.reviewedBy = actorId;
      c.reviewedAt = stamp(null, state.clock);
      c.revisedChunkId = revisedIds.join(',');
      notify(state, q.userId, 'correction_result', '您的纠错单 ' + cid + ' 已被采纳' + (revisedIds.length ? '，语料已修订（版本 +1）' : '') + '，答案已标注"已修订"（BR-12）。');
      return ok({ correction: c, question: q });
    }
    if (decision === 'reject') {
      if (!note) { return fail('驳回纠错必须填写理由（BR-12）。', 'BR-12'); }
      q.status = 'answered';
      c.status = 'rejected';
      c.reviewNote = note;
      c.reviewedBy = actorId;
      c.reviewedAt = stamp(null, state.clock);
      notify(state, q.userId, 'correction_result', '您的纠错单 ' + cid + ' 未被采纳：' + note);
      return ok({ correction: c, question: q });
    }
    return fail('未知的处理决定。', 'PR-10');
  }

  /* ------------------------------------------------------------------ *
   * 八、语料流水线与处置（FR-21~FR-24、FR-45、FR-65；BR-01/BR-08/BR-09/BR-18；ST-01~ST-13）
   * ------------------------------------------------------------------ */
  function uploadDocument(state, actorId, meta) {
    var u = findUser(state, actorId);
    if (!u) { return fail('未登录', 'PR-05'); }
    if (u.role !== 'teacher' && u.role !== 'sysadmin') {
      return fail('仅课程教师可上传语料（PR-05）。', 'PR-05');
    }
    if (u.role === 'teacher' && !isTeacherOf(state, actorId, meta.courseId)) {
      return fail('仅本课程教师可上传语料（PR-05）。', 'PR-05');
    }
    if (!meta.title || !meta.docType || !meta.text) {
      return fail('资料名称、类型与正文内容为必填项（FR-21）。', 'FR-21');
    }
    var doc = {
      id: nextId(state, 'doc', 'D'), courseId: meta.courseId, title: meta.title,
      docType: meta.docType, chapter: meta.chapter || '', version: meta.version || 1,
      status: 'uploaded', uploadedBy: actorId, uploadedAt: stamp(null, state.clock),
      reviewedBy: '', reviewedAt: '', rejectNote: '', offlineReason: '',
      pendingSince: '', lastRemindAt: '', text: meta.text
    };
    state.documents.push(doc);
    audit(state, actorId, 'upload_document', doc.id, '—', '已上传 v' + doc.version);
    runPipeline(state, doc.id);
    return ok({ document: doc });
  }
  /* BR-01（V-13）：语义分块。优先按标题/段落/代码块/公式/句末边界收束，
     单块上限 800 字、目标下限 500 字、相邻重叠 50 字，避免把代码或公式硬截断。 */
  function splitChunks(text, size, min, overlap) {
    var src = String(text || '').replace(/\r\n/g, '\n');
    var max = size || 800, target = Math.min(min || 500, max), ov = overlap || 50;
    var out = [], buf = '';
    function pushBuf() { if (buf.trim()) { out.push(buf.trim()); } buf = ''; }
    function splitLong(block) {
      var rest = block;
      while (rest.length > max) {
        var cut = -1;
        var marks = ['\n\n', '\n', '。', '；', '}', '```'];
        for (var i = 0; i < marks.length; i++) {
          var p = rest.lastIndexOf(marks[i], max);
          if (p >= target) { cut = p + marks[i].length; break; }
        }
        if (cut < 0) { cut = max; } /* 最后兜底：确实没有边界时才按上限截断 */
        out.push(rest.slice(0, cut).trim());
        rest = rest.slice(Math.max(0, cut - ov)).trim();
      }
      buf = rest;
    }
    var blocks = src.split(/\n{2,}/);
    blocks.forEach(function (block) {
      block = block.trim();
      if (!block) { return; }
      if (buf && (buf.length + 1 + block.length) <= max) { buf += '\n' + block; return; }
      if (buf) { pushBuf(); }
      if (block.length <= max) { buf = block; return; }
      splitLong(block);
      if (buf.length >= target) { pushBuf(); }
    });
    pushBuf();
    return out;
  }
  function runPipeline(state, docId, resumeStage) {
    var d = findDocument(state, docId);
    if (!d) { return fail('资料不存在。', 'FR-22'); }
    if (d.status !== 'uploaded' && d.status !== 'processing' && d.status !== 'process_failed') { return ok({ document: d }); }
    /* ST-01：进入统一对外状态"处理中" */
    d.status = 'processing';
    d.failedStage = '';
    if (resumeStage !== 'embedding') {
      d.stage = 'parsing';
      logEvent(state, 'system', 'pipeline_parse', 'ST-01', d.id);
      if (state.flags.parseFail || d._failParse) {
        d.status = 'process_failed'; /* ST-03 */
        d.failedStage = 'parsing';
        logEvent(state, 'system', 'pipeline_parse_failed', 'ST-03', d.id + '（解析异常，处理失败）');
        return ok({ document: d, failed: true });
      }
      /* ST-02：解析成功，语义分块（BR-01）；重试解析时清理旧切片，避免重复 */
      state.chunks = state.chunks.filter(function (c) { return c.docId !== d.id; });
      var pieces = splitChunks(d.text, state.params.chunkSize, state.params.chunkMin, state.params.chunkOverlap);
      pieces.forEach(function (p, i) {
        state.chunks.push({
          id: 'C' + d.id.slice(2) + '-S' + pad2(i + 1), docId: d.id, seq: i + 1,
          chapter: d.chapter || ('第' + (i + 1) + '节'), loc: '切片 ' + (i + 1) + '/' + pieces.length,
          text: p, version: 1, review: 'normal'
        });
      });
      logEvent(state, 'system', 'pipeline_chunked', 'ST-02', d.id + ' 共 ' + pieces.length + ' 个切片（语义分块，BR-01）');
    }
    /* ST-05：向量化（IF-02）→ 待审核 */
    d.stage = 'embedding';
    logEvent(state, 'system', 'pipeline_embed', 'ST-05', d.id);
    if (state.flags.embedFail || d._failEmbed) {
      d.status = 'process_failed'; /* ST-06 */
      d.failedStage = 'embedding';
      logEvent(state, 'system', 'pipeline_embed_failed', 'ST-06', d.id + '（IF-02 调用失败，处理失败）');
      return ok({ document: d, failed: true });
    }
    d.status = 'pending_review';
    d.stage = '';
    d.pendingSince = stamp(null, state.clock);
    logEvent(state, 'system', 'pipeline_done', 'ST-05', d.id + ' 共 ' + state.chunks.filter(function (c) { return c.docId === d.id; }).length + ' 个切片');
    return ok({ document: d });
  }
  function retryDocument(state, actorId, docId) {
    var d = findDocument(state, docId);
    if (!d) { return fail('资料不存在。', 'PR-05'); }
    var u = findUser(state, actorId);
    if (!(u && (u.role === 'sysadmin' || isTeacherOf(state, actorId, d.courseId)))) {
      return fail('仅本课程教师可重试流水线（PR-05）。', 'PR-05');
    }
    if (d.status !== 'process_failed') { return fail('仅"处理失败"资料可重试（ST-04/ST-07）。', 'ST-04'); }
    var resume = d.failedStage === 'embedding' ? 'embedding' : 'parsing';
    d.status = 'processing';
    return runPipeline(state, docId, resume);
  }
  function reviewDocument(state, actorId, docId, decision, note) {
    var d = findDocument(state, docId);
    if (!d) { return fail('资料不存在。', 'PR-06'); }
    var u = findUser(state, actorId);
    if (!(u && u.role === 'teacher' && isTeacherOf(state, actorId, d.courseId))) {
      return fail('仅本课程教师可审核语料（PR-06）。', 'PR-06');
    }
    if (d.status !== 'pending_review') { return fail('仅"待审核"资料可审核（ST-08/ST-09）。', 'ST-08'); }
    if (decision === 'pass') {
      d.status = 'published'; /* ST-08 */
      d.reviewedBy = actorId;
      d.reviewedAt = stamp(null, state.clock);
      audit(state, actorId, 'review_document', d.id, '待审核', '已发布');
      notify(state, d.uploadedBy, 'review_ok', '资料《' + d.title + '》审核通过并发布，切片已进入检索范围（AS-04）。');
      return ok({ document: d });
    }
    if (decision === 'reject') {
      if (!note) { return fail('驳回必须填写理由（ST-09）。', 'ST-09'); }
      d.status = 'rejected'; /* ST-09 */
      d.rejectNote = note;
      d.reviewedBy = actorId;
      d.reviewedAt = stamp(null, state.clock);
      audit(state, actorId, 'review_document', d.id, '待审核', '已驳回（' + note + '）');
      notify(state, d.uploadedBy, 'review_reject', '资料《' + d.title + '》被驳回：' + note);
      return ok({ document: d });
    }
    return fail('未知的审核决定。', 'PR-06');
  }
  function offlineDocument(state, actorId, docId, reason) {
    var d = findDocument(state, docId);
    if (!d) { return fail('资料不存在。', 'PR-07'); }
    var u = findUser(state, actorId);
    if (!(u && u.role === 'teacher' && isTeacherOf(state, actorId, d.courseId))) {
      return fail('仅本课程教师可下架语料（PR-07）。', 'PR-07');
    }
    if (!reason) { return fail('下架必须填写原因（BR-09）。', 'BR-09'); }
    if (d.status !== 'published') { return fail('仅"已发布"资料可下架（ST-10）。', 'ST-10'); }
    var before = d.status;
    d.status = 'offline'; /* ST-10：整份资料下架，操作粒度为 Document */
    d.offlineReason = reason;
    audit(state, actorId, 'offline_document', d.id, before, '已下架（' + reason + '）');
    logEvent(state, actorId, 'offline_document', 'ST-10/BR-09', d.id);
    /* V-13：下架优先于纠错采纳——自动关闭仍处于"纠错中"的关联纠错单并通知学生。 */
    var closed = 0;
    state.corrections.forEach(function (c) {
      if (c.status !== 'pending') { return; }
      var q = findQuestion(state, c.questionId);
      if (!q) { return; }
      var hit = (q.citations || []).some(function (cit) { return cit.docId === d.id; });
      if (hit && closeCorrectionForOffline(state, c, q, d)) { closed += 1; }
    });
    /* BR-16：通知引用过该资料收藏的学生 */
    var favUsers = {};
    state.questions.forEach(function (q) {
      if (!q.favorite) { return; }
      q.citations.forEach(function (c) { if (c.docId === d.id) { favUsers[q.userId] = true; } });
    });
    Object.keys(favUsers).forEach(function (uid) {
      notify(state, uid, 'offline', '您收藏的答案引用了《' + d.title + '》，该资料已下架：' + reason + '（BR-09）。');
    });
    return ok({ document: d, closedCorrections: closed });
  }
  /* BR-18（V-13）：抽检只登记问题与只读统计，不再直接触发资料/切片状态流转；
     确需下架时由教师走独立的"强制下架（ST-10）"操作。 */
  function sampleCheck(state, actorId, chunkId, note) {
    var ch = findChunk(state, chunkId);
    if (!ch) { return fail('切片不存在。', 'PR-17'); }
    var d = findDocument(state, ch.docId);
    var u = findUser(state, actorId);
    if (!(u && u.role === 'teacher' && isTeacherOf(state, actorId, d.courseId))) {
      return fail('仅本课程教师可抽检登记（PR-17）。', 'PR-17');
    }
    if (!note) { return fail('抽检必须填写抽检说明（BR-18）。', 'BR-18'); }
    logEvent(state, actorId, 'sample_record', 'BR-18', ch.id + '：' + note);
    audit(state, actorId, 'sample_check', ch.id, DOC_LABEL[d.status], DOC_LABEL[d.status] + '（仅登记，状态保持）');
    return ok({ mode: 'record', chunk: ch });
  }
  /* ST-11/ST-12 已废止（V-13）：保留函数名仅为兼容旧调用，返回明确提示。 */
  function reviewFlagged(state, actorId, chunkId) {
    return fail('"待复核"状态流转已废止（ST-11/ST-12，V-13）；低分答案仅在运营看板只读统计中关注，确需下架请走强制下架（ST-10）。', 'ST-12');
  }

  /* ------------------------------------------------------------------ *
   * 九、反馈 / 申诉 / 受限管理（FR-53、FR-66、FR-67；BR-17、BR-19、BR-20；PR-18）
   * ------------------------------------------------------------------ */
  function submitFeedback(state, actorId, docId, ftype, note) {
    var u = findUser(state, actorId);
    if (!u || u.role !== 'student') { return fail('仅学生可提交语料反馈（FR-66）。', 'FR-66'); }
    var d = findDocument(state, docId);
    if (!d) { return fail('资料不存在。', 'FR-66'); }
    var f = {
      id: nextId(state, 'feedback', 'FB'), userId: actorId, docId: docId,
      ftype: ftype || 'missing', note: note || '', status: 'pending',
      feedback: '', feedbackBy: '', feedbackAt: ''
    };
    state.feedbacks.push(f);
    return ok({ feedback: f });
  }
  function closeFeedback(state, actorId, fid, feedbackText, reviseChunkId, newText) {
    var f = state.feedbacks.filter(function (x) { return x.id === fid; })[0];
    if (!f) { return fail('反馈单不存在。', 'PR-18'); }
    var d = findDocument(state, f.docId);
    var u = findUser(state, actorId);
    if (!(u && u.role === 'teacher' && isTeacherOf(state, actorId, d.courseId))) {
      return fail('仅本课程教师可办结反馈（PR-18）。', 'PR-18');
    }
    if (!feedbackText) { return fail('办结前必须填写学生可见的反馈信息（BR-19）。', 'BR-19'); }
    f.status = 'closed';
    f.feedback = feedbackText;
    f.feedbackBy = actorId;
    f.feedbackAt = stamp(null, state.clock);
    notify(state, f.userId, 'feedback_reply', '您的反馈 ' + fid + ' 已办结：' + feedbackText);
    if (reviseChunkId && newText) {
      var ch = findChunk(state, reviseChunkId);
      if (ch) {
        ch.text = newText;
        ch.version = (ch.version || 1) + 1;
        audit(state, actorId, 'revise_chunk', ch.id, '版本 ' + (ch.version - 1), '版本 ' + ch.version + '（反馈 ' + fid + ' 联动修订）');
      }
    }
    return ok({ feedback: f });
  }
  function submitAppeal(state, actorId, vioId, reason) {
    var v = state.violations.filter(function (x) { return x.id === vioId; })[0];
    if (!v) { return fail('违规记录不存在。', 'PR-09'); }
    if (v.userId !== actorId) { return fail('仅可对本人违规提交申诉（PR-09）。', 'PR-09'); }
    if (v.status !== 'active') { return fail('仅"生效"状态的违规可申诉。', 'BR-17'); }
    var at = new Date(v.occurredAt.replace(' ', 'T'));
    if (now(state) > addDays(at, state.params.appealWindowDays)) {
      return fail('已超过申诉窗口（违规发生后 ' + state.params.appealWindowDays + ' 日内，BR-17）。', 'BR-17');
    }
    v.status = 'appealing';
    v.appealReason = reason || '';
    v.appealAt = stamp(null, state.clock);
    /* BR-17：申诉期间限制状态暂不解除（不在此处修改 limit） */
    return ok({ violation: v });
  }
  function reviewAppeal(state, actorId, vioId, decision, note) {
    var v = state.violations.filter(function (x) { return x.id === vioId; })[0];
    if (!v) { return fail('违规记录不存在。', 'PR-10'); }
    var u = findUser(state, actorId);
    if (!(u && u.role === 'teacher' && isTeacherOf(state, actorId, v.courseId || '__any__'))) {
      return fail('仅本课程教师可处理申诉（PR-10）。', 'PR-10');
    }
    if (v.status !== 'appealing') { return fail('仅"申诉中"的违规可审核。', 'BR-17'); }
    if (decision === 'accept') {
      v.status = 'withdrawn';
      v.reviewNote = note || '';
      changeCredit(state, v.userId, -v.points, '申诉成立，撤销违规 ' + v.id, v.id, actorId);
      var vu = findUser(state, v.userId);
      if (vu && vu.limit && vu.limit.type !== 'credit') {
        vu.limit = null; /* 申诉成立后解除由该违规触发的限制 */
        notify(state, v.userId, 'unrestrict', '申诉成立，您的提问限制已解除（BR-17）。');
      }
      audit(state, actorId, 'review_appeal', v.id, '生效', '已撤销（申诉成立）');
      notify(state, v.userId, 'unrestrict', '您的申诉已通过，违规 ' + v.id + ' 已撤销并恢复信用分。');
      return ok({ violation: v });
    }
    if (decision === 'reject') {
      if (!note) { return fail('驳回申诉必须填写理由。', 'BR-17'); }
      v.status = 'active';
      v.reviewNote = note;
      audit(state, actorId, 'review_appeal', v.id, '申诉中', '生效（维持）');
      notify(state, v.userId, 'violation', '您的申诉未通过：' + note);
      return ok({ violation: v });
    }
    return fail('未知的申诉审核决定。', 'PR-10');
  }
  function registerAbuse(state, actorId, userId, type, note) {
    var u = findUser(state, actorId);
    if (!(u && u.role === 'teacher')) { return fail('仅课程教师可登记滥用违规（PR-18）。', 'PR-18'); }
    if (!VIOLATION_LABEL[type]) { return fail('未知的违规类型。', 'BR-06'); }
    var taught = state.teachings.filter(function (x) { return x.userId === actorId; }).map(function (x) { return x.courseId; });
    var v = makeViolation(state, userId, type, null, 'manual', note || '', taught[0] || null);
    audit(state, actorId, 'register_abuse', userId, '正常', VIOLATION_LABEL[type] + '（' + (note || '') + '）');
    return ok({ violation: v });
  }
  function setRestriction(state, actorId, userId, restrict, reason) {
    var u = findUser(state, actorId);
    if (!(u && u.role === 'teacher')) { return fail('仅课程教师可人工限制/解除（PR-18）。', 'PR-18'); }
    if (!reason) { return fail('人工限制/解除必须填写原因并记审计日志（BR-20）。', 'BR-20'); }
    var target = findUser(state, userId);
    if (!target) { return fail('用户不存在。', 'PR-18'); }
    if (restrict) {
      target.limit = { type: 'abuse', until: fmtDT(addDays(now(state), state.params.blacklistBanDays)), reason: '教师人工限制：' + reason, manual: true };
      audit(state, actorId, 'set_restriction', userId, '正常', '限制提问 7 天（' + reason + '）');
      notify(state, userId, 'restriction', '您的提问功能被教师限制 7 天：' + reason + '（BR-20）。');
    } else {
      target.limit = null;
      audit(state, actorId, 'set_restriction', userId, '限制中', '解除（' + reason + '）');
      notify(state, userId, 'unrestrict', '您的提问限制已解除：' + reason);
    }
    return ok({ user: target });
  }

  /* ------------------------------------------------------------------ *
   * 十、FAQ / 定时任务（FR-43；BR-08；NFR-02）
   * ------------------------------------------------------------------ */
  function addFaq(state, actorId, courseId, question, answer, keywords) {
    var u = findUser(state, actorId);
    if (!(u && u.role === 'teacher' && isTeacherOf(state, actorId, courseId))) {
      return fail('仅本课程教师可维护课程问答集（PR-18）。', 'PR-18');
    }
    if (!question || !answer) { return fail('问题与标准答案为必填（FR-43）。', 'FR-43'); }
    var f = {
      id: nextId(state, 'faq', 'FAQ'), courseId: courseId, question: question,
      answer: answer, keywords: keywords || [], enabled: true, createdBy: actorId
    };
    state.faqs.push(f);
    return ok({ faq: f });
  }
  /* 每日配额重置（NFR-02 幂等）：配额按自然日统计，本任务仅登记重置日期（重复执行幂等跳过） */
  function dailyQuotaReset(state) {
    var t = today(state);
    if (state.lastQuotaResetDate === t) { return ok({ reset: false, date: t, idempotent: true }); }
    state.lastQuotaResetDate = t;
    logEvent(state, 'system', 'quota_reset', 'NFR-02/BR-03', t + ' 每日配额重置（幂等）');
    return ok({ reset: true, date: t });
  }
  /* 审核提醒（BR-08，候选 M-08）：待审核超 72 小时提醒教师，每 72 小时一次（幂等） */
  function reviewReminders(state) {
    var n = 0;
    state.documents.forEach(function (d) {
      if (d.status !== 'pending_review' || !d.pendingSince) { return; }
      var since = new Date(d.pendingSince.replace(' ', 'T'));
      var hours = (now(state) - since) / 3600000;
      if (hours >= state.params.reviewRemindHours) {
        var last = d.lastRemindAt ? new Date(d.lastRemindAt.replace(' ', 'T')) : null;
        if (!last || (now(state) - last) / 3600000 >= state.params.reviewRemindHours) {
          notify(state, teacherOfCourse(state, d.courseId), 'review_remind', '资料《' + d.title + '》待审核已超过 ' + state.params.reviewRemindHours + ' 小时（BR-08），请及时处理。');
          d.lastRemindAt = stamp(null, state.clock);
          n += 1;
        }
      }
    });
    return ok({ reminded: n });
  }

  /* ------------------------------------------------------------------ *
   * 十一、查询与视图（FR-64；PR-11、PR-12、PR-15）
   * ------------------------------------------------------------------ */
  function citationsOf(state, q) {
    return (q.citations || []).map(function (c) {
      var ch = findChunk(state, c.chunkId);
      var d = findDocument(state, c.docId);
      var offline = !d || d.status === 'offline';
      return Object.assign({}, c, {
        offline: offline, review: ch ? ch.review : 'normal',
        chunkVersion: ch ? ch.version : 1
      });
    });
  }
  function listQuestions(state, actorId, filters) {
    filters = filters || {};
    var u = findUser(state, actorId);
    if (!u) { return fail('未登录', 'PR-11'); }
    var rows = state.questions.filter(function (q) { return !q.deleted; });
    if (u.role === 'student') {
      rows = rows.filter(function (q) { return q.userId === actorId; });
    } else if (u.role === 'teacher') {
      var taught = state.teachings.filter(function (x) { return x.userId === actorId; }).map(function (x) { return x.courseId; });
      rows = rows.filter(function (q) { return taught.indexOf(q.courseId) >= 0; });
    } else if (u.role !== 'sysadmin') {
      return fail('权限不足（PR-11）。', 'PR-11');
    }
    if (filters.courseId) { rows = rows.filter(function (q) { return q.courseId === filters.courseId; }); }
    if (filters.status) { rows = rows.filter(function (q) { return q.status === filters.status; }); }
    if (filters.source) { rows = rows.filter(function (q) { return q.source === filters.source; }); }
    if (filters.keyword) {
      var k = filters.keyword.toLowerCase();
      rows = rows.filter(function (q) {
        return q.question.toLowerCase().indexOf(k) >= 0 || userLabel(state, q.userId).toLowerCase().indexOf(k) >= 0 || q.userId.toLowerCase().indexOf(k) >= 0;
      });
    }
    return ok({ rows: rows.slice().reverse() });
  }
  function listCorrections(state, actorId, filters) {
    var u = findUser(state, actorId);
    if (!u) { return fail('未登录', 'PR-11'); }
    var rows = state.corrections.slice();
    if (u.role === 'student') {
      rows = rows.filter(function (c) { return c.userId === actorId; });
    } else if (u.role === 'teacher') {
      var taught = state.teachings.filter(function (x) { return x.userId === actorId; }).map(function (x) { return x.courseId; });
      rows = rows.filter(function (c) {
        var q = findQuestion(state, c.questionId);
        return q && taught.indexOf(q.courseId) >= 0;
      });
    } else if (u.role !== 'sysadmin') { return fail('权限不足（PR-11）。', 'PR-11'); }
    if (filters && filters.status) { rows = rows.filter(function (c) { return c.status === filters.status; }); }
    return ok({ rows: rows.slice().reverse() });
  }
  function listAuditLogs(state, actorId) {
    var u = findUser(state, actorId);
    if (!(u && u.role === 'sysadmin')) { return fail('仅系统管理员可查询审计日志（PR-15）。', 'PR-15'); }
    return ok({ rows: state.auditLogs.slice().reverse() });
  }
  /* BR-21（V-13）：低分关注列表——只读统计，不改变资料/切片状态。
     聚合口径：以答案引用的首个切片为同一答案组（演示口径，见 A 报告 A.2 M-15）。 */
  function attentionList(state, actorId, courseId) {
    var u = findUser(state, actorId);
    if (!u) { return fail('未登录', 'PR-12'); }
    if (u.role === 'student') { return fail('学生无权查看质量关注统计（PR-12）。', 'PR-12'); }
    if (u.role === 'teacher' && (!courseId || !isTeacherOf(state, actorId, courseId))) {
      return fail('教师仅可查看本课程质量关注统计（PR-12）。', 'PR-12');
    }
    var groups = {};
    state.questions.forEach(function (q) {
      if (q.deleted || q.status !== 'answered' || !q.rating || !(q.citations || []).length) { return; }
      var ch = findChunk(state, q.citations[0].chunkId);
      var d = ch ? findDocument(state, ch.docId) : null;
      if (!d || (courseId && d.courseId !== courseId)) { return; }
      var key = q.citations[0].chunkId;
      if (!groups[key]) { groups[key] = { chunkId: key, docTitle: d.title, chapter: ch.chapter, loc: ch.loc, unhelp: 0, total: 0 }; }
      groups[key].total += 1;
      if (q.rating === 'unhelpful') { groups[key].unhelp += 1; }
    });
    var rows = Object.keys(groups).map(function (k) { return groups[k]; }).filter(function (g) {
      return g.total >= state.params.unhelpFlagMinRatings && g.unhelp / g.total >= state.params.unhelpFlagRate;
    }).map(function (g) {
      return { type: 'rating', chunkId: g.chunkId, docTitle: g.docTitle, chapter: g.chapter, loc: g.loc, unhelp: g.unhelp, total: g.total, rate: Math.round(g.unhelp / g.total * 100) };
    });
    var samples = state.auditLogs.filter(function (a) {
      if (a.action !== 'sample_check') { return false; }
      var ch = findChunk(state, a.target);
      var d = ch ? findDocument(state, ch.docId) : null;
      return d && (!courseId || d.courseId === courseId);
    }).slice(-10).map(function (a) {
      var ch = findChunk(state, a.target);
      var d = ch ? findDocument(state, ch.docId) : null;
      return { type: 'sample', chunkId: a.target, docTitle: d ? d.title : '', chapter: ch ? ch.chapter : '', loc: ch ? ch.loc : '', at: a.at, note: a.after };
    });
    return ok({ rows: rows, samples: samples });
  }
  /* 看板（FR-61/FR-69；PR-12）：教师仅本课程，系统管理员全局 */
  function dashboard(state, actorId, courseId) {
    var u = findUser(state, actorId);
    if (!u) { return fail('未登录', 'PR-12'); }
    if (u.role === 'student') { return fail('学生无权查看看板与统计（PR-12）。', 'PR-12'); }
    var scopeAll = u.role === 'sysadmin' && !courseId;
    if (u.role === 'teacher') {
      if (!courseId || !isTeacherOf(state, actorId, courseId)) {
        return fail('教师仅可查看本课程看板（PR-12）。', 'PR-12');
      }
    }
    var qs = state.questions.filter(function (q) { return !q.deleted && q.source !== 'faq'; });
    var ds = state.documents;
    if (courseId) {
      qs = qs.filter(function (q) { return q.courseId === courseId; });
      ds = ds.filter(function (d) { return d.courseId === courseId; });
    }
    var t = today(state);
    var todayAsks = qs.filter(function (q) { return q.askedAt.slice(0, 10) === t; }).length;
    var refused = qs.filter(function (q) { return q.status === 'refused'; }).length;
    var answered = qs.filter(function (q) { return q.status === 'answered'; }).length;
    var total = qs.length;
    var attention = attentionList(state, actorId, courseId);
    var attentionCount = attention.ok ? (attention.rows.length + attention.samples.length) : 0;
    var kpis = {
      todayAsks: todayAsks,
      totalAsks: total,
      hitRate: total ? Math.round(answered / total * 100) : 0,
      refuseRate: total ? Math.round(refused / total * 100) : 0,
      pendingReviews: ds.filter(function (d) { return d.status === 'pending_review'; }).length,
      openCorrections: state.corrections.filter(function (c) {
        if (c.status !== 'pending') { return false; }
        var q = findQuestion(state, c.questionId);
        return q && (!courseId || q.courseId === courseId);
      }).length,
      attentionCount: attentionCount
    };
    /* 近 7 日提问量与拒答量 */
    var days = [], askSeries = [], refuseSeries = [];
    for (var i = 6; i >= 0; i--) {
      var dd = fmtDate(addDays(now(state), -i));
      days.push(dd.slice(5));
      askSeries.push(qs.filter(function (q) { return q.askedAt.slice(0, 10) === dd; }).length);
      refuseSeries.push(qs.filter(function (q) { return q.askedAt.slice(0, 10) === dd && q.status === 'refused'; }).length);
    }
    /* 切片被引用排行（FR-62） */
    var citeCount = {};
    qs.forEach(function (q) { (q.citations || []).forEach(function (c) { citeCount[c.chunkId] = (citeCount[c.chunkId] || 0) + 1; }); });
    var topChunks = Object.keys(citeCount).map(function (id) {
      var ch = findChunk(state, id);
      var d = ch ? findDocument(state, ch.docId) : null;
      return { chunkId: id, title: d ? d.title : id, count: citeCount[id] };
    }).sort(function (a, b) { return b.count - a.count; }).slice(0, 5);
    return ok({
      kpis: kpis, days: days, askSeries: askSeries, refuseSeries: refuseSeries,
      topChunks: topChunks, zeroHitTerms: state.zeroHitTerms.slice(-8).reverse(),
      attention: attention.ok ? attention : { rows: [], samples: [] },
      scope: scopeAll ? '全局' : (findCourse(state, courseId) || {}).name || courseId
    });
  }
  function setParam(state, actorId, code, value) {
    var u = findUser(state, actorId);
    if (!(u && u.role === 'sysadmin')) { return fail('仅系统管理员可配置参数（PR-13）。', 'PR-13'); }
    if (!(code in state.params)) { return fail('未知参数：' + code, 'PR-13'); }
    var before = state.params[code];
    state.params[code] = value;
    /* BR-14：变更仅对新提问/新语料生效（不回溯修改任何已有记录），审计留痕 */
    audit(state, actorId, 'set_param', code, String(before), String(value) + '（BR-14：仅对新提问/新语料生效）');
    return ok({ code: code, before: before, after: value });
  }

  /* ------------------------------------------------------------------ *
   * 十二、导出（UMD）
   * ------------------------------------------------------------------ */
  return {
    DEFAULT_PARAMS: DEFAULT_PARAMS, DOC: DOC, DOC_LABEL: DOC_LABEL,
    CHUNK_REVIEW_LABEL: CHUNK_REVIEW_LABEL, Q: Q, Q_LABEL: Q_LABEL,
    VIOLATION_LABEL: VIOLATION_LABEL, ERR_TYPE_LABEL: ERR_TYPE_LABEL,
    UNHELP_REASON_LABEL: UNHELP_REASON_LABEL, NOTIFY_LABEL: NOTIFY_LABEL,
    ROLES: ROLES, ROLE_LABEL: ROLE_LABEL,
    createState: createState, now: now, today: today, setClock: setClock,
    advanceHours: advanceHours, advanceDays: advanceDays,
    findUser: findUser, findCourse: findCourse, findDocument: findDocument,
    findChunk: findChunk, findQuestion: findQuestion, findCorrection: findCorrection,
    userLabel: userLabel, visibleCourseIds: visibleCourseIds, isTeacherOf: isTeacherOf,
    isEnrolled: isEnrolled, teacherOfCourse: teacherOfCourse,
    notify: notify, audit: audit, changeCredit: changeCredit, logEvent: logEvent,
    limitActive: limitActive, askGate: askGate, quotaUsed: quotaUsed, quotaLeft: quotaLeft,
    makeViolation: makeViolation, activeViolations: activeViolations,
    tokenize: tokenize, scoreChunk: scoreChunk, searchableChunks: searchableChunks,
    search: search, matchFaq: matchFaq, ask: ask, composeAnswer: composeAnswer,
    isInjection: isInjection,
    rateAnswer: rateAnswer, favorite: favorite, deleteQuestion: deleteQuestion,
    submitCorrection: submitCorrection, reviewCorrection: reviewCorrection,
    uploadDocument: uploadDocument, runPipeline: runPipeline, retryDocument: retryDocument,
    reviewDocument: reviewDocument, offlineDocument: offlineDocument,
    sampleCheck: sampleCheck, reviewFlagged: reviewFlagged,
    submitFeedback: submitFeedback, closeFeedback: closeFeedback,
    submitAppeal: submitAppeal, reviewAppeal: reviewAppeal,
    registerAbuse: registerAbuse, setRestriction: setRestriction,
    addFaq: addFaq, dailyQuotaReset: dailyQuotaReset, reviewReminders: reviewReminders,
    citationsOf: citationsOf,
    listQuestions: listQuestions, listCorrections: listCorrections,
    listAuditLogs: listAuditLogs, dashboard: dashboard, attentionList: attentionList,
    setParam: setParam,
    esc: esc, fmtDT: fmtDT, fmtDate: fmtDate
  };
});
