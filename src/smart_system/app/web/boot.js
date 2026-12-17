(function (root) {
  'use strict';

  const core = root.SEApp.core;

  document.addEventListener('DOMContentLoaded', function () {
    const panels = ['login', 'password', 'courses'];
    const view = document.getElementById('view');
    const notice = document.getElementById('notice');
    const logout = document.getElementById('logout');
    const refresh = document.getElementById('refresh');
    const messages = {
      INVALID_PASSWORD: '当前密码有误。',
      WEAK_PASSWORD: '新密码至少 8 位，须包含小写字母、大写字母、数字、符号中的三类。',
      VALIDATION_ERROR: '请检查输入内容。',
      PASSWORD_CHANGE_REQUIRED: '请先修改初始密码。',
      UNAUTHENTICATED: '请重新登录。',
      FORBIDDEN: '当前账号没有课程访问权限。',
      CSRF_FAILED: '会话校验失败，请刷新页面后重试。'
    };

    function message(error) {
      return messages[error.code] || error.message || '请求失败，请重试。';
    }

    function showNotice(text) {
      notice.textContent = text;
      notice.hidden = !text;
    }

    function showPanel(name) {
      document.getElementById('loading').hidden = true;
      for (const panel of panels) {
        document.getElementById(panel + '-panel').hidden = panel !== name;
      }
      document.getElementById('account').hidden = !core.state.user;
      document.getElementById('account-id').textContent = core.state.user?.id || '';
    }

    function showLogin(text = '') {
      core.state.user = null;
      core.state.csrf = null;
      view.replaceChildren();
      showPanel('login');
      showNotice(text);
    }

    async function loadCourses() {
      const user = core.state.user;
      refresh.disabled = true;
      view.setAttribute('aria-busy', 'true');
      try {
        const html = await core.renderView('courses');
        if (core.state.user === user) view.innerHTML = html;
      } catch (error) {
        if (core.state.user === user) showNotice(message(error));
      } finally {
        refresh.disabled = false;
        view.setAttribute('aria-busy', 'false');
      }
    }

    async function enterSession(data) {
      core.state.user = data.user;
      core.state.csrf = data.csrf_token;
      if (data.user.must_change_password) {
        showPanel('password');
      } else {
        showPanel('courses');
        await loadCourses();
      }
    }

    function bindForm(id, submit) {
      const form = document.getElementById(id);
      const button = form.querySelector('button[type="submit"]');
      form.addEventListener('submit', async function (event) {
        event.preventDefault();
        if (button.disabled) return;
        button.disabled = true;
        showNotice('');
        try {
          await submit(Object.fromEntries(new FormData(form)));
          form.reset();
        } catch (error) {
          showNotice(id === 'login-form' && error.status === 401 ? '账号或密码有误。' : message(error));
        } finally {
          button.disabled = false;
        }
      });
    }

    core.onUnauthenticated = () => showLogin('请重新登录。');
    bindForm('login-form', async (body) => {
      await enterSession(await core.api('/auth/login', { method: 'POST', body }));
    });
    bindForm('password-form', async (body) => {
      await core.api('/auth/change-password', { method: 'POST', body });
      showLogin('密码已更新，请用新密码重新登录。');
    });
    refresh.addEventListener('click', () => {
      showNotice('');
      loadCourses();
    });
    logout.addEventListener('click', async () => {
      logout.disabled = true;
      try {
        await core.api('/auth/logout', { method: 'POST' });
        showLogin();
      } catch (error) {
        showNotice(message(error));
      } finally {
        logout.disabled = false;
      }
    });

    core.api('/auth/me').then(enterSession).catch((error) => {
      showLogin(error.status === 401 ? '' : message(error));
    });
  });
})(globalThis);
