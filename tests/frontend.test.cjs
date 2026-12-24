const test = require('node:test');
const assert = require('node:assert/strict');
const { harness } = require('./support/frontend_harness.cjs');

test('course view renders escaped values from the catalog endpoint', async () => {
  const h = harness();
  h.respond(() => ({
    courses: [{ id: 1, code: 'CS101', name: '<script>alert(1)</script>', term: '秋季', visibility: 'public', schedule: '周一 1-2 节' }]
  }));
  const html = await h.app.core.renderView('courses');
  assert.match(html, /1 门可见课程/);
  assert.match(html, /CS101/);
  assert.match(html, /公开课程/);
  assert.match(html, /上课时间：周一 1-2 节/);
  assert.ok(html.includes('&lt;script&gt;alert(1)&lt;/script&gt;'));
  assert.ok(!html.includes('<script>alert(1)</script>'));
  assert.equal(h.calls[0].url, '/api/courses');
  assert.equal(h.calls[0].init.credentials, 'same-origin');
});

test('course view renders the empty state', async () => {
  const h = harness();
  const html = await h.app.core.renderView('courses');
  assert.match(html, /暂无可见课程/);
  assert.doesNotMatch(html, /course-card/);
});

test('scaffold sends the session CSRF token on logout', async () => {
  const h = harness();
  h.app.core.state.csrf = 'csrf-token';
  await h.app.core.api('/auth/logout', { method: 'POST' });
  const call = h.calls[0];
  assert.equal(call.url, '/api/auth/logout');
  assert.equal(call.init.method, 'POST');
  assert.equal(call.init.headers['X-CSRF-Token'], 'csrf-token');
});
