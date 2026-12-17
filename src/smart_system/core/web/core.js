/* Classic script: attaches to the single global namespace SEApp.
 * No ES modules and no CommonJS exports. Load order is defined by <script> tags:
 * core.js -> charts.js -> app views -> app boot.js.
 */
(function (root) {
  'use strict';

  const SE = root.SEApp = root.SEApp || {};
  const core = SE.core = SE.core || {};
  const views = core.views = core.views || {};

  core.state = core.state || {
    csrf: null,
    user: null,
    view: null,
    views: views
  };

  core.esc = function (value) {
    return String(value == null ? '' : value).replace(/[&<>"']/g, function (ch) {
      return { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch];
    });
  };

  core.getCookie = function (name) {
    if (typeof document === 'undefined' || !document.cookie) return null;
    const prefix = name + '=';
    const item = document.cookie.split('; ').find(function (part) {
      return part.indexOf(prefix) === 0;
    });
    return item ? decodeURIComponent(item.slice(prefix.length)) : null;
  };

  core.registerView = function (id, descriptor) {
    if (!id || !descriptor || typeof descriptor.render !== 'function') {
      throw new Error('registerView requires an id and a render function');
    }
    views[id] = descriptor;
    return descriptor;
  };

  core.getView = function (id) {
    return views[id] || null;
  };

  core.renderView = async function (id, params) {
    const view = views[id];
    if (!view) throw new Error('Unknown view: ' + id);
    return await view.render(params || {});
  };

  core.api = async function (path, options) {
    options = options || {};
    const method = String(options.method || 'GET').toUpperCase();
    const query = new URLSearchParams();
    if (options.params) {
      Object.keys(options.params).forEach(function (key) {
        const value = options.params[key];
        if (value !== undefined && value !== null && value !== '') {
          query.set(key, String(value));
        }
      });
    }
    const suffix = query.toString() ? '?' + query.toString() : '';
    const base = (options.baseUrl || core.apiBase || '') + '/api' + path + suffix;
    const headers = { Accept: 'application/json' };
    if (options.body !== undefined) headers['Content-Type'] = 'application/json';
    if (method !== 'GET') {
      headers['X-CSRF-Token'] = core.state.csrf || core.getCookie('app_csrf') || '';
    }
    const response = await fetch(base, {
      method: method,
      headers: headers,
      credentials: 'same-origin',
      body: options.body === undefined ? undefined : JSON.stringify(options.body)
    });
    let payload = null;
    try {
      payload = await response.json();
    } catch (err) {
      payload = null;
    }
    if (response.status === 401) {
      const error = (payload && payload.error) || {};
      if (path !== '/auth/login') {
        core.state.user = null;
        if (typeof core.onUnauthenticated === 'function') core.onUnauthenticated();
      }
      const failure = new Error(error.message || 'Authentication required');
      failure.code = error.code || 'UNAUTHENTICATED';
      failure.status = 401;
      throw failure;
    }
    if (!response.ok || (payload && payload.ok === false)) {
      const error = (payload && payload.error) || {};
      const failure = new Error(error.message || 'Request failed');
      failure.code = error.code || ('HTTP_' + response.status);
      failure.status = response.status;
      failure.rule = error.rule || '';
      failure.details = error.details || null;
      throw failure;
    }
    return payload ? payload.data : null;
  };

  core.toast = function (message, options) {
    if (typeof document === 'undefined') return;
    let node = document.getElementById('toast');
    if (!node) {
      node = document.createElement('div');
      node.id = 'toast';
      document.body.appendChild(node);
    }
    node.textContent = String(message == null ? '' : message);
    node.className = 'toast show' + (options && options.error ? ' error' : '');
    setTimeout(function () {
      node.className = 'toast';
    }, (options && options.duration) || 3000);
  };

  core.refresh = async function () {
    if (typeof document === 'undefined') return;
    const target = document.getElementById('view');
    const title = document.getElementById('viewTitle');
    if (!target || !core.state.view) return;
    const view = views[core.state.view];
    if (!view) return;
    if (title) title.textContent = view.title || core.state.view;
    try {
      target.innerHTML = await core.renderView(core.state.view);
      if (typeof view.after === 'function') view.after(target);
    } catch (error) {
      target.innerHTML = '<div class="card error">' +
        core.esc(error.message || 'Request failed') + '</div>';
    }
  };

  core.start = async function (options) {
    if (typeof document === 'undefined') return;
    options = options || {};
    const nav = document.getElementById('nav');
    if (nav) {
      nav.innerHTML = Object.keys(views).map(function (id) {
        const view = views[id];
        if (!view.navLabel) return '';
        return '<button type="button" class="nav-item" data-view="' + core.esc(id) + '">' +
          core.esc(view.navLabel) + '</button>';
      }).join('');
      nav.addEventListener('click', function (event) {
        const button = event.target.closest('[data-view]');
        if (!button) return;
        core.state.view = button.getAttribute('data-view');
        core.refresh();
      });
    }
    core.state.view = options.home || Object.keys(views)[0] || null;
    await core.refresh();
  };

  core.onUnauthenticated = function () {
    if (typeof document !== 'undefined') core.toast('Please log in again', { error: true });
  };
})(typeof globalThis !== 'undefined' ? globalThis : this);
