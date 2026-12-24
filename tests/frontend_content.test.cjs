const test = require('node:test');
const assert = require('node:assert/strict');
const { harness } = require('./support/frontend_harness.cjs');

test('documents view renders escaped courses, documents and manager controls', async () => {
  const h = harness();
  h.respond((url) => {
    if (url === '/api/courses') {
      return { courses: [{ id: 1, code: 'SE101', name: '<b>软件工程</b>', term: '秋季', visibility: 'public' }] };
    }
    if (url === '/api/courses/1/documents') {
      return {
        can_manage: true,
        documents: [
          { id: 5, title: '<script>x</script>', doc_type: 'md', status: 'pending_review', char_count: 12, reason: '' },
          { id: 6, title: '已发布讲义', doc_type: 'txt', status: 'published', char_count: 8, reason: '' }
        ]
      };
    }
    return {};
  });
  const html = await h.app.core.renderView('documents');
  assert.ok(html.includes('&lt;b&gt;软件工程&lt;/b&gt;'));
  assert.ok(html.includes('&lt;script&gt;x&lt;/script&gt;'));
  assert.ok(!html.includes('<script>x</script>'));
  assert.match(html, /待审核/);
  assert.match(html, /已发布/);
  assert.match(html, /提交审核/);
  assert.match(html, /data-doc-action="approve"/);
  assert.match(html, /data-doc-action="offline"/);
  assert.match(html, /data-doc-open="5"/);
  assert.match(html, /data-doc-open="6"/);
  assert.match(html, /查看正文/);
  assert.deepEqual(h.calls.map((call) => call.url), ['/api/courses', '/api/courses/1/documents']);
  assert.equal(h.calls[1].init.credentials, 'same-origin');
});

test('documents view opens a document detail on click and closes it again', async () => {
  const h = harness();
  h.respond((url) => {
    if (url === '/api/courses') {
      return { courses: [{ id: 1, code: 'SE101', name: '课程', term: '秋季', visibility: 'public' }] };
    }
    if (url === '/api/courses/1/documents') {
      return {
        can_manage: false,
        documents: [{ id: 5, title: '已发布讲义', doc_type: 'md', status: 'published', char_count: 10, reason: '' }]
      };
    }
    if (url === '/api/documents/5') {
      return { id: 5, title: '已发布讲义', content: '正文 <b>内容</b>', chunk_count: 2 };
    }
    return {};
  });
  await h.app.core.renderView('documents');
  const view = h.app.core.getView('documents');
  assert.equal(typeof view.after, 'function');
  const handlers = {};
  const list = {
    addEventListener(type, handler) {
      if (type === 'click') handlers.click = handler;
    }
  };
  const target = {
    querySelector(selector) {
      return selector === '.doc-list' ? list : null;
    },
    querySelectorAll() {
      return [];
    }
  };
  view.after(target);
  assert.equal(typeof handlers.click, 'function');
  function itemClick() {
    return {
      target: {
        closest(selector) {
          if (selector === 'input, textarea, select, [data-doc-action], .doc-actions') return null;
          if (selector === '[data-doc-id]') {
            return { getAttribute(name) { return name === 'data-doc-id' ? '5' : null; } };
          }
          return null;
        }
      }
    };
  }
  await handlers.click(itemClick());
  const opened = await h.app.core.renderView('documents');
  assert.ok(opened.includes('正文 &lt;b&gt;内容&lt;/b&gt;'));
  assert.ok(opened.includes('data-doc-close="5"'));
  assert.match(opened, /共 2 个切片/);
  assert.equal(h.calls[h.calls.length - 1].url, '/api/documents/5');
  await handlers.click(itemClick());
  const closed = await h.app.core.renderView('documents');
  assert.ok(!closed.includes('data-doc-close="5"'));
  assert.match(closed, /查看正文/);
});

test('documents view hides upload form for non-managers and shows empty list', async () => {
  const h = harness();
  h.respond((url) => {
    if (url === '/api/courses') {
      return { courses: [{ id: 2, code: 'SE102', name: '课程', term: '秋季', visibility: 'enrolled' }] };
    }
    return { can_manage: false, documents: [] };
  });
  const html = await h.app.core.renderView('documents');
  assert.doesNotMatch(html, /提交审核/);
  assert.match(html, /仅系统管理员或本课程授课教师/);
  assert.match(html, /暂无可见资料/);
  assert.doesNotMatch(html, /data-doc-action=/);
});

test('qa view renders search and ask forms with escaped course option', async () => {
  const h = harness();
  h.respond(() => ({
    courses: [{ id: 3, code: 'QA101', name: '问答课 <i>', term: '春季', visibility: 'public' }]
  }));
  const html = await h.app.core.renderView('qa');
  assert.match(html, /资料检索/);
  assert.match(html, /课程提问/);
  assert.match(html, /id="qa-course-select"/);
  assert.match(html, /id="search-form"/);
  assert.match(html, /id="ask-form"/);
  assert.ok(html.includes('问答课 &lt;i&gt;'));
  assert.equal(h.calls[0].url, '/api/courses');
});

test('documents and qa views show the no-course empty state', async () => {
  const h = harness();
  const documents = await h.app.core.renderView('documents');
  const qa = await h.app.core.renderView('qa');
  assert.match(documents, /暂无可见课程/);
  assert.match(qa, /暂无可见课程/);
});

test('qa submission sends question through the session API with CSRF header', async () => {
  const h = harness();
  h.app.core.state.csrf = 'csrf-token';
  h.respond((url, init) => {
    if (init.method === 'POST') {
      return { id: 9, question: '需求', answer: '答案', refused: false, citations: [] };
    }
    return { courses: [] };
  });
  await h.app.core.api('/courses/3/qa', { method: 'POST', body: { question: '需求' } });
  const call = h.calls[0];
  assert.equal(call.url, '/api/courses/3/qa');
  assert.equal(call.init.method, 'POST');
  assert.equal(call.init.headers['X-CSRF-Token'], 'csrf-token');
  assert.equal(call.init.headers['Content-Type'], 'application/json');
  assert.equal(call.init.body, JSON.stringify({ question: '需求' }));
});
