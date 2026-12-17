// No-build frontend harness: executes classic scripts in page order in a
// single global namespace, without a browser or a bundler.
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');

const ROOT = path.resolve(__dirname, '..', '..');
const FILES = [
  'src/smart_system/core/web/core.js',
  'src/smart_system/app/web/views/courses.js',
  'src/smart_system/app/web/views/documents.js',
  'src/smart_system/app/web/views/qa.js'
];

function harness() {
  const calls = [];
  let responder = () => ({ courses: [] });

  delete globalThis.SEApp;
  globalThis.fetch = async (url, init) => {
    calls.push({ url: String(url), init: init || {} });
    const data = responder(String(url), init || {});
    return {
      ok: true,
      status: 200,
      json: async () => ({ ok: true, data: data, message: 'OK' })
    };
  };

  for (const relative of FILES) {
    const absolute = path.join(ROOT, relative);
    const source = fs.readFileSync(absolute, 'utf8');
    vm.runInThisContext(source, { filename: relative });
  }

  return {
    app: globalThis.SEApp,
    calls: calls,
    respond(handler) {
      responder = handler;
    }
  };
}

module.exports = { harness };
