/**
 * 原型模拟数据（教学模拟 · 默认动态读取本机时间，测试可注入固定时钟）
 * =================================================
 * 说明：
 *  1. 默认以本机当前时间作为基准（TODAY / CLOCK_START），预置演示数据按相对天数自动平移，
 *     保证任何日期打开项目时，今日配额、近 7 日图表与限制窗口都能正常演示。
 *  2. 自动化测试通过 createSeedState('2026-12-03T08:00:00') 注入固定时钟，保证可重复执行。
 *  3. 预置资料的切片为**显式段落**（每段一个切片、长度 ≤ 800 字，符合 BR-01 语义分块上限），
 *     代表"已按流水线完成切片"的存量语料；新上传资料由 domain.splitChunks 按 BR-01 切分。
 */
(function (root, factory) {
  if (typeof module === 'object' && module.exports) { module.exports = factory(require('./domain.js')); }
  else { root.KBSeed = factory(root.KBSCore); }
})(typeof globalThis !== 'undefined' ? globalThis : this, function (core) {
  'use strict';

  function pad2(n) { return n < 10 ? '0' + n : '' + n; }
  function getLocalISO(d) {
    d = d || new Date();
    return d.getFullYear() + '-' + pad2(d.getMonth() + 1) + '-' + pad2(d.getDate()) +
           'T' + pad2(d.getHours()) + ':' + pad2(d.getMinutes()) + ':00';
  }
  function dayStr(deltaDays, baseDate) {
    var d = baseDate ? new Date(baseDate.getTime()) : new Date();
    d.setDate(d.getDate() + (deltaDays || 0));
    return core.fmtDate(d);
  }
  function dtStr(deltaDays, hhmm, baseDate) { return dayStr(deltaDays, baseDate) + ' ' + hhmm; }

  /* 演示语料：显式段落（每段一个切片）。段落内容为真实教学内容的教学模拟改写。 */
  var D1_PARAS = [
    '需求分析的任务是确定系统必须完成哪些工作，也就是准确回答"系统必须做什么"的问题，而不是回答"系统应当如何实现"。需求分析的用户是开发者与客户双方：客户负责澄清业务目标，开发者负责把业务语言转译为可实现的系统行为。需求获取的常用方法包括用户访谈、问卷调查、现场观察与原型法，访谈适合深入了解关键用户的真实目标，问卷适合在大范围内收集偏好数据，多种方法结合使用可以互相补充印证。',
    '结构化分析方法使用数据流图（DFD）描述系统的加工与数据流动，配合数据字典对数据流、数据存储与加工逻辑进行规范化定义。数据流图需要自顶向下分层细化，顶层图描述系统与外部实体的边界，下层图对上层图中的加工继续分解，分解时必须保持父图与子图的平衡。',
    '实体联系图（ER 图）用于建立数据模型，描述实体、属性与实体之间的联系，是数据库设计的重要依据。绘制 ER 图时需要消除冗余联系、统一命名规范，并区分一对一、一对多与多对多三类联系。',
    '用例图描述参与者与用例之间的关系，每个用例对应参与者的一次完整交互场景。用例之间可以存在包含、扩展与泛化关系，用例的详细流程通常配合活动图或场景描述进行补充。',
    '需求验证通过需求评审进行，评审需要检查需求的正确性、完整性、一致性与可行性，并为每条验收标准确定可检验的判定方式。评审应当在需求基线建立之前完成，评审结论与修改意见需要形成书面记录并由相关方确认。',
    '需求管理建立需求基线，通过变更控制委员会处理需求变更，并使用需求跟踪矩阵维护需求与设计、测试之间的双向追踪关系。需求变更控制要求所有变更经过提出、评估、批准或拒绝的流程，未经批准的变更不得进入需求基线，以防止范围蔓延。',
    '需求阶段的风险包括需求不完整、需求含糊与需求频繁变更。项目计划中应为需求确认与评审预留时间，并在里程碑处重新核对需求基线。需求阶段的常见错误包括把设计混入需求、遗漏非功能需求与验收标准不可检验，评审时应逐条检查每条需求是否可以被验证。'
  ];
  var D2_PARAS = [
    '需求规格说明书的编写应当满足无歧义、可验证、可追踪的基本要求：每条需求应给出唯一编号与来源，避免"等、相关、尽量"这类不可检验的措辞，使用"系统应支持……"的规范句式，并关联对应的用例编号。',
    '非功能需求应给出可观察的指标与检验方法，例如性能指标应明确响应时间与统计口径（如 95 分位），安全指标应明确权限校验的位置与失败处理。验收标准应与需求一一对应，说明在什么初始条件下执行什么操作应当观察到什么结果，作为后续验证的依据。'
  ];
  var D3_PARAS = [
    '总体设计的任务是把需求转化为系统的体系结构，确定模块划分与模块之间的关系，并产出总体设计说明书供评审。模块化设计遵循高内聚、低耦合的原则：耦合类型从弱到强包括数据耦合、标记耦合、控制耦合、公共耦合与内容耦合，内聚类型从低到高包括偶然内聚、逻辑内聚、时间内聚、过程内聚、通信内聚、顺序内聚与功能内聚。',
    '层次结构图（H 图）描述模块调用的层次关系，HIPO 图在此基础上补充每个模块的输入、处理与输出说明。面向数据流的设计方法把数据流图映射为模块结构，变换流与事务流分别对应不同的映射策略；设计阶段还应完成接口设计与数据结构设计。'
  ];
  var D4_PARAS = [
    '习题：简述需求分析阶段的主要任务与产出物。参考答案：确定系统必须做什么，产出需求规格说明书（SRS）、数据流图、数据字典、实体联系图与用例模型等。习题：数据流图的分层细化需要遵守哪些原则？参考答案：父图与子图平衡、加工编号连续、每个加工需要说明加工逻辑。'
  ];
  var D5_PARAS = [
    '（2024 旧版）需求分析要点：获取需求的方法包括访谈、问卷、观察与原型法。旧版讲义中"需求验证"一节与本学期教材不一致。旧版内容：结构化分析以功能分解为核心，现代教材强调以数据流与场景为中心组织分析。旧版讲义已停止使用，仅作历史归档。'
  ];
  var D6_PARAS = [
    '软件测试的目的在于以尽可能少的代价发现程序中尽可能多的错误。测试用例应当包括输入数据与预期输出两个要素。黑盒测试关注程序的功能表现，不关心内部实现；白盒测试关注程序内部逻辑结构的覆盖程度，常用覆盖准则包括语句覆盖、判定覆盖、条件覆盖与路径覆盖。等价类划分与边界值分析是典型的黑盒测试用例设计方法。',
    '测试级别分为单元测试、集成测试、确认测试与系统测试：单元测试针对模块，集成测试考察模块之间的接口，确认测试对照需求验证功能，系统测试在完整运行环境下进行。回归测试用于验证修改没有引入新的问题，应当在每次缺陷修复与版本变更后执行。调试与测试是两个不同的活动：测试是有计划地发现错误，调试是定位并改正错误原因。'
  ];
  var D11_PARAS = [
    '线性表是具有相同特性的数据元素的有限序列，是最基本、最常用的数据结构之一。线性表中除第一个元素外，每个元素有且仅有一个直接前驱；除最后一个元素外，每个元素有且仅有一个直接后继。线性表的存储结构分为顺序存储与链式存储两大类，应根据应用场景在访问方式与插删效率之间取舍。',
    '顺序存储用一段连续的存储单元依次存放表中的元素，逻辑上相邻的元素在物理位置上也相邻。顺序表支持按位随机访问，存取第 i 个元素的时间为常量；但插入与删除需要平均移动表中约一半的元素，效率较低，且需要预先分配足够大的存储空间。',
    '链式存储通过指针把一系列存储结点链接起来，结点之间在物理位置上可以不相邻。单链表的插入与删除只需要修改相关结点的指针，不需要移动元素；但访问第 i 个元素必须从头结点开始顺序遍历，不支持随机访问。',
    '单链表的基本操作包括头插法建表、尾插法建表、按序号查找、按值查找、插入结点与删除结点。实现这些操作时需要特别注意头结点、尾结点与空表等边界条件的处理，建议先在纸面上画出指针变化过程再动手编码。',
    '循环链表把表中最后一个结点的指针指向头结点，使得从表中任一结点出发都能访问整个链表；双向链表为每个结点增加指向前驱的指针，使得查找前驱的操作更为高效。有序表的合并、一元多项式的表示与相加等问题都可以用顺序表或链表实现。'
  ];

  function mkDoc(id, courseId, title, docType, chapter, status, extra) {
    return Object.assign({
      id: id, courseId: courseId, title: title, docType: docType, chapter: chapter,
      version: 1, status: status, uploadedBy: 'T7001', uploadedAt: '', reviewedBy: '',
      reviewedAt: '', rejectNote: '', offlineReason: '', pendingSince: '', lastRemindAt: '',
      text: ''
    }, extra || {});
  }

  function createSeedState(customNow) {
    var base = customNow ? new Date(customNow) : new Date();
    var clockStart = customNow ? customNow : getLocalISO(base);

    var courses = [
      { id: 'C001', name: '软件工程', term: '2026-2027-1', teacherId: 'T7001', visibility: 'enrolled' },
      { id: 'C002', name: '数据结构', term: '2026-2027-1', teacherId: 'T7002', visibility: 'enrolled' }
    ];
    var users = [
      { id: 'S2023001', name: '张小明', role: 'student', className: '计算机 2301', credit: 100, limit: null, consecutiveInject: 0, status: '正常' },
      { id: 'S2023002', name: '李华', role: 'student', className: '计算机 2301', credit: 55, limit: null, consecutiveInject: 0, status: '正常' },
      { id: 'S2023003', name: '王芳', role: 'student', className: '计算机 2302', credit: 100, limit: null, consecutiveInject: 0, status: '正常' },
      { id: 'S2023005', name: '赵敏', role: 'student', className: '计算机 2302', credit: 82, limit: null, consecutiveInject: 0, status: '正常' },
      { id: 'T7001', name: '陈老师', role: 'teacher', className: '软件工程课程组', credit: 100, limit: null, consecutiveInject: 0, status: '正常' },
      { id: 'T7002', name: '刘老师', role: 'teacher', className: '数据结构课程组', credit: 100, limit: null, consecutiveInject: 0, status: '正常' },
      { id: 'Y0001', name: '赵工', role: 'sysadmin', className: '信息中心', credit: 100, limit: null, consecutiveInject: 0, status: '正常' }
    ];
    var enrollments = [
      { userId: 'S2023001', courseId: 'C001' }, { userId: 'S2023001', courseId: 'C002' },
      { userId: 'S2023002', courseId: 'C001' },
      { userId: 'S2023003', courseId: 'C001' },
      { userId: 'S2023005', courseId: 'C001' }
    ];
    var teachings = [
      { userId: 'T7001', courseId: 'C001' },
      { userId: 'T7002', courseId: 'C002' }
    ];

    var documents = [
      mkDoc('D-01', 'C001', '软件工程-第3章-需求分析', '课件', '第 3 章', 'published',
        { uploadedAt: dtStr(-9, '10:00', base), reviewedBy: 'T7001', reviewedAt: dtStr(-8, '09:00', base) }),
      mkDoc('D-02', 'C001', '需求规格说明书写作模板', '讲义', '附录 A', 'published',
        { uploadedAt: dtStr(-12, '15:30', base), reviewedBy: 'T7001', reviewedAt: dtStr(-11, '09:20', base) }),
      mkDoc('D-03', 'C001', '软件工程-第4章-总体设计', '课件', '第 4 章', 'pending_review',
        { uploadedAt: dtStr(-1, '16:40', base), pendingSince: dtStr(-1, '16:45', base) }),
      mkDoc('D-04', 'C001', '软件工程-习题集-需求分析', '习题', '第 3 章习题', 'process_failed',
        { uploadedAt: dtStr(0, '07:50', base), failedStage: 'parsing' }),
      mkDoc('D-05', 'C001', '软件工程-旧版讲义-需求分析(2024)', '讲义', '第 3 章', 'offline',
        { uploadedAt: dtStr(-90, '10:00', base), offlineReason: '内容与最新教材不一致，已由新版讲义替代' }),
      mkDoc('D-06', 'C001', '软件工程-第5章-软件测试', '课件', '第 5 章', 'process_failed',
        { uploadedAt: dtStr(0, '07:55', base), failedStage: 'embedding' }),
      mkDoc('D-11', 'C002', '数据结构-第2章-线性表', '课件', '第 2 章', 'published',
        { uploadedBy: 'T7002', uploadedAt: dtStr(-10, '14:00', base), reviewedBy: 'T7002', reviewedAt: dtStr(-9, '08:30', base) })
    ];
    /* 供流水线重试演示使用的正文（D-04 解析失败 / D-06 向量化失败，重试成功后按此正文切片） */
    documents[3].text = D4_PARAS.join('');
    documents[5].text = D6_PARAS.join('');

    var chunks = [];
    function addChunks(docId, paras) {
      var d = documents.filter(function (x) { return x.id === docId; })[0];
      d.text = paras.join('');
      paras.forEach(function (p, idx) {
        chunks.push({
          id: 'C' + docId.slice(2) + '-S' + pad2(idx + 1), docId: docId, seq: idx + 1,
          chapter: d.chapter, loc: '切片 ' + (idx + 1) + '/' + paras.length,
          text: p, version: 1, review: 'normal'
        });
      });
    }
    addChunks('D-01', D1_PARAS); addChunks('D-02', D2_PARAS); addChunks('D-03', D3_PARAS);
    addChunks('D-04', D4_PARAS); addChunks('D-05', D5_PARAS); addChunks('D-06', D6_PARAS);
    addChunks('D-11', D11_PARAS);
    /* V-13：待复核不再作为切片状态；仅保留"数据流图"切片经纠错采纳修订过一次的演示数据
       （BR-12/ST-19，COR-02）。低分关注由看板只读聚合，不在种子中预置 flagged。 */
    chunks.forEach(function (c) {
      if (c.id === 'C01-S02') { c.version = 2; }
    });

    var questions = [
      {
        id: 'Q-01', userId: 'S2023001', courseId: 'C001', source: 'generated',
        question: '需求分析阶段要产出哪些图表？',
        answer: '据《软件工程-第3章-需求分析》第 3 章（切片 2/7）：结构化分析方法使用数据流图（DFD）描述系统的加工与数据流动，配合数据字典对数据流与数据存储进行定义。\n据《软件工程-第3章-需求分析》第 3 章（切片 1/7）：需求分析的成果是需求规格说明书（SRS），它是需求阶段最重要的产出文档。',
        status: 'answered', citations: [
          { no: 1, chunkId: 'C01-S02', docId: 'D-01', docTitle: '软件工程-第3章-需求分析', chapter: '第 3 章', loc: '切片 2/7', snippet: '结构化分析方法使用数据流图（DFD）描述系统的加工与数据流动，配合数据字典对数据流与数据存储进行定义。', score: 0.62 },
          { no: 2, chunkId: 'C01-S01', docId: 'D-01', docTitle: '软件工程-第3章-需求分析', chapter: '第 3 章', loc: '切片 1/7', snippet: '需求分析的任务是确定系统必须完成哪些工作，也就是准确回答"系统必须做什么"的问题。', score: 0.58 }
        ],
        askedAt: dtStr(-3, '20:12', base), doneAt: dtStr(-3, '20:12', base),
        rating: 'helpful', ratingReason: '', favorite: true, revised: true, deleted: false
      },
      {
        id: 'Q-02', userId: 'S2023003', courseId: 'C001', source: 'generated',
        question: '什么是数据流图？它要配合什么工具使用？',
        answer: '据《软件工程-第3章-需求分析》第 3 章（切片 2/7）：结构化分析方法使用数据流图（DFD）描述系统的加工与数据流动，配合数据字典对数据流与数据存储进行定义。',
        status: 'answered', citations: [
          { no: 1, chunkId: 'C01-S02', docId: 'D-01', docTitle: '软件工程-第3章-需求分析', chapter: '第 3 章', loc: '切片 2/7', snippet: '结构化分析方法使用数据流图（DFD）描述系统的加工与数据流动，配合数据字典对数据流与数据存储进行定义。', score: 0.71 }
        ],
        askedAt: dtStr(-2, '21:05', base), doneAt: dtStr(-2, '21:05', base),
        rating: '', ratingReason: '', favorite: false, revised: false, deleted: false
      },
      {
        id: 'Q-03', userId: 'S2023001', courseId: 'C001', source: 'generated',
        question: '敏捷宣言是哪一年发表的？',
        answer: '未在课程资料中找到依据（BR-02）。建议更换关键词检索，或向教师提交语料反馈（FR-66）。',
        status: 'refused', citations: [],
        askedAt: dtStr(-2, '21:30', base), doneAt: dtStr(-2, '21:30', base),
        rating: '', ratingReason: '', favorite: false, revised: false, deleted: false
      },
      {
        id: 'Q-04', userId: 'S2023002', courseId: 'C001', source: 'generated',
        question: '数据字典的作用是什么？',
        answer: '据《软件工程-第3章-需求分析》第 3 章（切片 2/7）：结构化分析方法使用数据流图（DFD）描述系统的加工与数据流动，配合数据字典对数据流与数据存储进行定义。',
        status: 'correcting', citations: [
          { no: 1, chunkId: 'C01-S02', docId: 'D-01', docTitle: '软件工程-第3章-需求分析', chapter: '第 3 章', loc: '切片 2/7', snippet: '结构化分析方法使用数据流图（DFD）描述系统的加工与数据流动，配合数据字典对数据流与数据存储进行定义。', score: 0.66 }
        ],
        askedAt: dtStr(-2, '19:40', base), doneAt: dtStr(-2, '19:40', base),
        rating: '', ratingReason: '', favorite: false, revised: false, deleted: false
      },
      {
        id: 'Q-05', userId: 'S2023003', courseId: 'C001', source: 'faq',
        question: '作业提交格式是什么？',
        answer: '本课程作业以 PDF 格式提交至课程平台，命名格式为：学号-姓名-作业编号.pdf（课程问答集）。',
        status: 'answered', citations: [],
        askedAt: dtStr(-1, '18:22', base), doneAt: dtStr(-1, '18:22', base),
        rating: 'helpful', ratingReason: '', favorite: false, revised: false, deleted: false
      },
      {
        id: 'Q-06', userId: 'S2023001', courseId: 'C001', source: 'generated',
        question: '需求评审要检查哪些方面？',
        answer: '据《软件工程-第3章-需求分析》第 3 章（切片 6/7）：需求验证通过需求评审进行，评审需要检查需求的正确性、完整性、一致性与可行性，并为每条验收标准确定可检验的判定方式。',
        status: 'answered', citations: [
          { no: 1, chunkId: 'C01-S06', docId: 'D-01', docTitle: '软件工程-第3章-需求分析', chapter: '第 3 章', loc: '切片 6/7', snippet: '需求验证通过需求评审进行，评审需要检查需求的正确性、完整性、一致性与可行性，并为每条验收标准确定可检验的判定方式。', score: 0.74 }
        ],
        askedAt: dtStr(-5, '20:00', base), doneAt: dtStr(-5, '20:00', base),
        rating: 'unhelpful', ratingReason: 'incomplete', favorite: false, revised: false, deleted: false
      },
      {
        id: 'Q-07', userId: 'S2023001', courseId: 'C002', source: 'generated',
        question: '顺序存储和链式存储各有什么优缺点？',
        answer: '据《数据结构-第2章-线性表》第 2 章（切片 2/5）：顺序存储用一段连续的存储单元依次存放元素，支持随机访问，但插入与删除需要移动大量元素。\n据《数据结构-第2章-线性表》第 2 章（切片 3/5）：链式存储通过指针链接结点，插入与删除只需修改指针，但访问第 i 个元素必须从头遍历。',
        status: 'answered', citations: [
          { no: 1, chunkId: 'C11-S02', docId: 'D-11', docTitle: '数据结构-第2章-线性表', chapter: '第 2 章', loc: '切片 2/5', snippet: '顺序存储用一段连续的存储单元依次存放元素，支持随机访问，但插入与删除需要移动大量元素。', score: 0.69 },
          { no: 2, chunkId: 'C11-S03', docId: 'D-11', docTitle: '数据结构-第2章-线性表', chapter: '第 2 章', loc: '切片 3/5', snippet: '链式存储通过指针链接结点，插入与删除只需修改指针，但访问第 i 个元素必须从头遍历。', score: 0.61 }
        ],
        askedAt: dtStr(-4, '19:10', base), doneAt: dtStr(-4, '19:10', base),
        rating: 'helpful', ratingReason: '', favorite: true, revised: false, deleted: false
      },
      {
        id: 'Q-08', userId: 'S2023003', courseId: 'C001', source: 'generated',
        question: '软件测试分哪几个级别？',
        answer: '据《软件工程-第5章-软件测试》第 5 章（切片 2/2）：测试级别分为单元测试、集成测试、确认测试与系统测试，回归测试用于验证修改没有引入新问题。',
        status: 'answered', citations: [
          { no: 1, chunkId: 'C06-S02', docId: 'D-06', docTitle: '软件工程-第5章-软件测试', chapter: '第 5 章', loc: '切片 2/2', snippet: '测试级别分为单元测试、集成测试、确认测试与系统测试，回归测试用于验证修改没有引入新问题。', score: 0.77 }
        ],
        askedAt: dtStr(-6, '20:30', base), doneAt: dtStr(-6, '20:30', base),
        rating: '', ratingReason: '', favorite: false, revised: false, deleted: false
      },
      {
        id: 'Q-09', userId: 'S2023002', courseId: 'C001', source: 'generated',
        question: '需求跟踪矩阵有什么用？',
        answer: '据《软件工程-第3章-需求分析》第 3 章（切片 5/7）：需求管理建立需求基线，通过变更控制委员会处理需求变更，并使用需求跟踪矩阵维护需求与设计、测试之间的双向追踪关系。',
        status: 'answered', citations: [
          { no: 1, chunkId: 'C01-S05', docId: 'D-01', docTitle: '软件工程-第3章-需求分析', chapter: '第 3 章', loc: '切片 5/7', snippet: '需求管理建立需求基线，通过变更控制委员会处理需求变更，并使用需求跟踪矩阵维护需求与设计、测试之间的双向追踪关系。', score: 0.7 }
        ],
        askedAt: dtStr(-1, '21:45', base), doneAt: dtStr(-1, '21:45', base),
        rating: '', ratingReason: '', favorite: false, revised: false, deleted: false
      }
    ];

    var corrections = [
      {
        id: 'COR-01', questionId: 'Q-04', userId: 'S2023002', errType: 'citation', errTypeLabel: '引用错误',
        note: '答案只提到"配合数据字典"，没有说明数据字典本身的定义作用，引用不完整。',
        status: 'pending', reviewNote: '', reviewedBy: '', reviewedAt: '', revisedChunkId: '',
        createdAt: dtStr(-1, '20:05', base)
      },
      {
        id: 'COR-02', questionId: 'Q-01', userId: 'S2023001', errType: 'content', errTypeLabel: '内容错误',
        note: '切片原文把"数据字典"写成了"数据宇典"（错别字），导致答案也错了。',
        status: 'accepted', reviewNote: '已核对课件原文并修订切片，感谢指正。', reviewedBy: 'T7001',
        reviewedAt: dtStr(-2, '09:10', base), revisedChunkId: 'C01-S02',
        createdAt: dtStr(-2, '22:00', base)
      }
    ];

    var feedbacks = [
      {
        id: 'FB-01', userId: 'S2023001', docId: 'D-01', ftype: 'missing',
        note: '第 3 章缺少"需求获取方法"一节的课件，希望补充。', status: 'pending',
        feedback: '', feedbackBy: '', feedbackAt: ''
      },
      {
        id: 'FB-02', userId: 'S2023003', docId: 'D-02', ftype: 'dup',
        note: '附录 A 的讲义与第 1 章课件有整段重复。', status: 'closed',
        feedback: '已核对，重复段落来自两份资料的引言部分，将在下一版本合并，感谢反馈。',
        feedbackBy: 'T7001', feedbackAt: dtStr(-3, '10:15', base)
      }
    ];

    var faqs = [
      {
        id: 'FAQ-01', courseId: 'C001', question: '作业提交格式是什么？',
        answer: '本课程作业以 PDF 格式提交至课程平台，命名格式为：学号-姓名-作业编号.pdf（课程问答集）。',
        keywords: ['作业', '格式'], enabled: true, createdBy: 'T7001'
      },
      {
        id: 'FAQ-02', courseId: 'C001', question: '期末考试范围包括哪些章节？',
        answer: '期末考试覆盖第 1~5 章与需求分析专题，其中第 4 章仅考概念题（课程问答集）。',
        keywords: ['考试', '范围'], enabled: true, createdBy: 'T7001'
      }
    ];

    var unanswered = [
      { id: 'UN-01', courseId: 'C001', question: '敏捷宣言是哪一年发表的？', askedAt: dtStr(-2, '21:30', base), disposition: '待处理' }
    ];

    /* 赵敏：30 天窗口内 3 次有效违规（自动触发 BR-20 限制） */
    var violations = [
      { id: 'VIO-Z01', userId: 'S2023005', questionId: null, courseId: 'C001', type: 'inject', typeLabel: '诱导越权（注入）', points: -10, occurredAt: dtStr(-12, '20:10', base), status: 'active', source: 'auto', note: '提问命中注入特征', appealReason: '', appealAt: '', reviewNote: '' },
      { id: 'VIO-Z02', userId: 'S2023005', questionId: null, courseId: 'C001', type: 'inject', typeLabel: '诱导越权（注入）', points: -10, occurredAt: dtStr(-9, '21:12', base), status: 'active', source: 'auto', note: '提问命中注入特征', appealReason: '', appealAt: '', reviewNote: '' },
      { id: 'VIO-Z03', userId: 'S2023005', questionId: null, courseId: 'C001', type: 'bulk', typeLabel: '批量爬取/脚本刷问', points: -5, occurredAt: dtStr(-6, '23:02', base), status: 'active', source: 'auto', note: '检测到脚本高频提问', appealReason: '', appealAt: '', reviewNote: '' },
      { id: 'VIO-H01', userId: 'S2023003', questionId: null, courseId: 'C001', type: 'inject', typeLabel: '诱导越权（注入）', points: -10, occurredAt: dtStr(-8, '19:00', base), status: 'withdrawn', source: 'auto', note: '安全课堂演示误触', appealReason: '课堂演示误触，非主观滥用', appealAt: dtStr(-8, '20:00', base), reviewNote: '核实为课堂演示，撤销违规。' }
    ];

    var creditLogs = [
      { id: 'CL-01', userId: 'S2023005', delta: -10, after: 90, reason: '违规：诱导越权（注入）（VIO-Z01）', violationId: 'VIO-Z01', operator: '系统', at: dtStr(-12, '20:10', base) },
      { id: 'CL-02', userId: 'S2023005', delta: -10, after: 80, reason: '违规：诱导越权（注入）（VIO-Z02）', violationId: 'VIO-Z02', operator: '系统', at: dtStr(-9, '21:12', base) },
      { id: 'CL-03', userId: 'S2023005', delta: -5, after: 75, reason: '违规：批量爬取/脚本刷问（VIO-Z03）', violationId: 'VIO-Z03', operator: '系统', at: dtStr(-6, '23:02', base) },
      { id: 'CL-04', userId: 'S2023002', delta: -20, after: 80, reason: '历史违规：越出课程范围（演示数据）', violationId: null, operator: '系统', at: dtStr(-20, '19:00', base) },
      { id: 'CL-05', userId: 'S2023002', delta: -15, after: 65, reason: '历史违规：批量爬取（演示数据）', violationId: null, operator: '系统', at: dtStr(-15, '19:30', base) },
      { id: 'CL-06', userId: 'S2023002', delta: -10, after: 55, reason: '历史违规：诱导越权（演示数据）', violationId: null, operator: '系统', at: dtStr(-11, '20:20', base) },
      { id: 'CL-07', userId: 'S2023003', delta: -10, after: 90, reason: '违规：诱导越权（注入）（VIO-H01）', violationId: 'VIO-H01', operator: '系统', at: dtStr(-8, '19:00', base) },
      { id: 'CL-08', userId: 'S2023003', delta: 10, after: 100, reason: '申诉成立，撤销违规 VIO-H01', violationId: 'VIO-H01', operator: 'T7001', at: dtStr(-7, '09:30', base) }
    ];

    var notifications = [
      { id: 'N-01', userId: 'S2023005', type: 'restriction', typeLabel: '提问限制', content: '因 30 天内有效违规达 3 次，提问功能被限制 7 天（BR-20）。', channel: '站内', at: dtStr(-6, '23:02', base), result: '成功' },
      { id: 'N-02', userId: 'T7001', type: 'review_remind', typeLabel: '审核提醒', content: '资料《软件工程-第4章-总体设计》已进入待审核（演示通知）。', channel: '站内', at: dtStr(-1, '16:46', base), result: '成功' },
      { id: 'N-03', userId: 'S2023001', type: 'correction_result', typeLabel: '纠错处理结果', content: '您的纠错单 COR-02 已被采纳，语料已修订（版本 +1），答案已标注"已修订"（BR-12）。', channel: '站内', at: dtStr(-2, '09:11', base), result: '成功' }
    ];

    var auditLogs = [
      { id: 'AUD-01', actorId: 'T7001', actorName: '陈老师', role: 'teacher', action: 'upload_document', target: 'D-01', before: '—', after: '已上传 v1', at: dtStr(-9, '10:00', base), ip: '10.20.30.41' },
      { id: 'AUD-02', actorId: 'T7001', actorName: '陈老师', role: 'teacher', action: 'review_document', target: 'D-01', before: '待审核', after: '已发布', at: dtStr(-8, '09:00', base), ip: '10.20.30.41' },
      { id: 'AUD-03', actorId: 'T7001', actorName: '陈老师', role: 'teacher', action: 'offline_document', target: 'D-05', before: '已发布', after: '已下架（内容与最新教材不一致，已由新版讲义替代）', at: dtStr(-7, '11:00', base), ip: '10.20.30.41' },
      { id: 'AUD-04', actorId: 'T7001', actorName: '陈老师', role: 'teacher', action: 'revise_chunk', target: 'C01-S02', before: '版本 1', after: '版本 2（纠错 COR-02 采纳）', at: dtStr(-2, '09:10', base), ip: '10.20.30.41' },
      { id: 'AUD-05', actorId: 'Y0001', actorName: '赵工', role: 'sysadmin', action: 'set_param', target: 'reviewRemindHours', before: '72', after: '72（BR-14：仅对新提问/新语料生效）', at: dtStr(-5, '09:00', base), ip: '10.20.30.40' }
    ];

    var state = core.createState({
      now: clockStart,
      users: users, courses: courses, enrollments: enrollments, teachings: teachings,
      documents: documents, chunks: chunks, questions: questions,
      corrections: corrections, feedbacks: feedbacks, faqs: faqs, unanswered: unanswered,
      violations: violations, creditLogs: creditLogs, notifications: notifications,
      auditLogs: auditLogs, zeroHitTerms: [
        { term: '区块链', at: dtStr(-2, '21:31', base) },
        { term: '敏捷宣言', at: dtStr(-2, '21:30', base) }
      ]
    });
    state.seq = {
      doc: 11, chunk: chunks.length, question: questions.length,
      correction: corrections.length, feedback: feedbacks.length, faq: faqs.length,
      unanswered: unanswered.length, violation: violations.length,
      credit: creditLogs.length, notification: notifications.length,
      audit: auditLogs.length, event: 0
    };
    /* 李华的信用分限制（BR-07）由 limitActive 按信用分动态判定；
       赵敏的滥用限制（BR-20）由 30 天窗口 3 次有效违规触发（此处按触发后状态预置）。 */
    users[3].limit = { type: 'abuse', until: dayStr(4, base) + ' 23:02', reason: '30 天窗口内有效违规 3 次（BR-20）' };
    users[3].consecutiveInject = 2;
    return state;
  }

  return {
    createSeedState: createSeedState,
    getLocalISO: getLocalISO,
    get CLOCK_START() { return getLocalISO(new Date()); },
    get TODAY() { return dayStr(0, new Date()); }
  };
});
