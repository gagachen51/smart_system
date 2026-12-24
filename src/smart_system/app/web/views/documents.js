/* 经典脚本：课程资料视图（阶段 4）。
 * 通过核心 SEApp.core 发请求；不复制业务规则，只负责展示与调用接口。
 * 资料可见性与审核权限由服务端判定，页面只按 can_manage 决定是否显示管理控件。
 * 点击资料卡片/标题/“查看正文”可展开正文（GET /api/documents/{id}，未发布资料对非管理员返回 404）。
 */
(function (root) {
  'use strict';

  const core = root.SEApp.core;
  let selectedCourseId = null;
  let openDocumentId = null;

  const STATUS_LABELS = {
    uploaded: '已上传',
    processing: '处理中',
    pending_review: '待审核',
    published: '已发布',
    rejected: '已驳回',
    process_failed: '处理失败',
    offline: '已下架'
  };

  function optionList(courses, selected) {
    return courses.map(function (course) {
      const value = String(course.id);
      return '<option value="' + core.esc(value) + '"' +
        (String(selected) === value ? ' selected' : '') + '>' +
        core.esc(course.code + ' · ' + course.name) + '</option>';
    }).join('');
  }

  function managerControls(doc) {
    const buttons = [];
    if (doc.status === 'process_failed') {
      buttons.push('<button type="button" class="button" data-doc-action="retry" data-doc-id="' +
        core.esc(doc.id) + '">重新处理</button>');
    }
    if (doc.status === 'pending_review') {
      buttons.push('<button type="button" class="button" data-doc-action="approve" data-doc-id="' +
        core.esc(doc.id) + '">通过</button>');
      buttons.push('<button type="button" class="button" data-doc-action="reject" data-doc-id="' +
        core.esc(doc.id) + '">驳回</button>');
    }
    if (doc.status === 'published') {
      buttons.push('<button type="button" class="button" data-doc-action="offline" data-doc-id="' +
        core.esc(doc.id) + '">下架</button>');
    }
    if (!buttons.length) return '';
    return '<div class="doc-actions">' +
      '<input class="doc-reason" data-reason-for="' + core.esc(doc.id) +
      '" maxlength="200" placeholder="驳回/下架原因（驳回与下架必填）">' +
      '<div class="doc-buttons">' + buttons.join('') + '</div></div>';
  }

  function detailBlock(detail) {
    const content = detail.content == null ? '' : String(detail.content);
    const chunks = detail.chunk_count == null ? '' : '共 ' + detail.chunk_count + ' 个切片 · ';
    return '<div class="doc-detail">' +
      '<p class="doc-meta">' + core.esc(chunks) + '资料 ID ' + core.esc(detail.id) + '</p>' +
      '<pre class="doc-content">' + core.esc(content) + '</pre>' +
      '<button type="button" class="button" data-doc-close="' + core.esc(detail.id) + '">收起</button>' +
      '</div>';
  }

  function documentItem(doc, canManage, detail) {
    const status = doc.status;
    const open = Boolean(detail && String(detail.id) === String(doc.id));
    const toggle = open
      ? '<span class="doc-open-hint">已展开</span>'
      : '<button type="button" class="link-button" data-doc-open="' + core.esc(doc.id) + '">查看正文</button>';
    return '<li class="card doc-item" data-doc-id="' + core.esc(doc.id) + '">' +
      '<div class="doc-head"><h3><button type="button" class="doc-title-link" data-doc-open="' +
      core.esc(doc.id) + '" title="点击查看正文">' + core.esc(doc.title) + '</button></h3>' +
      '<span class="pill status-' + core.esc(status) + '">' +
      core.esc(STATUS_LABELS[status] || status) + '</span></div>' +
      '<p class="doc-meta">' + core.esc(doc.doc_type) + ' · ' + core.esc(doc.char_count) + ' 字 · ' +
      toggle + '</p>' +
      (doc.reason ? '<p class="doc-reason-text">原因：' + core.esc(doc.reason) + '</p>' : '') +
      (open ? detailBlock(detail) : '') +
      (canManage ? managerControls(doc) : '') +
      '</li>';
  }

  function uploadForm() {
    return '<form id="doc-upload-form" class="card doc-upload">' +
      '<h3>上传资料</h3>' +
      '<div class="form-row">' +
      '<label>标题<input name="title" maxlength="120" required></label>' +
      '<label>类型<select name="doc_type">' +
      '<option value="md">md</option><option value="txt">txt</option>' +
      '</select></label></div>' +
      '<label>正文<textarea name="content" rows="6" maxlength="100000" required></textarea></label>' +
      '<button class="button primary" type="submit">提交审核</button>' +
      '</form>';
  }

  core.registerView('documents', {
    title: '课程资料',
    navLabel: '课程资料',
    async render() {
      const catalog = await core.api('/courses');
      const courses = catalog.courses || [];
      if (courses.length === 0) {
        return '<p class="card empty-state">暂无可见课程，无法查看资料。</p>';
      }
      if (selectedCourseId === null || !courses.some(function (course) {
        return String(course.id) === String(selectedCourseId);
      })) {
        selectedCourseId = courses[0].id;
      }
      const data = await core.api('/courses/' + encodeURIComponent(selectedCourseId) + '/documents');
      const documents = data.documents || [];
      let detail = null;
      if (openDocumentId !== null && documents.some(function (doc) {
        return String(doc.id) === String(openDocumentId);
      })) {
        try {
          detail = await core.api('/documents/' + encodeURIComponent(openDocumentId));
        } catch (error) {
          openDocumentId = null;
          detail = null;
          core.toast(error.message || '读取资料失败', { error: true });
        }
      }
      if (openDocumentId !== null && !detail) {
        openDocumentId = null;
      }
      const toolbar = '<div class="toolbar"><label>课程<select id="doc-course-select">' +
        optionList(courses, selectedCourseId) + '</select></label>' +
        '<span class="pill">' + documents.length + ' 份可见资料</span></div>';
      const list = documents.length
        ? '<ul class="doc-list">' + documents.map(function (doc) {
          return documentItem(doc, Boolean(data.can_manage), detail);
        }).join('') + '</ul>'
        : '<p class="card empty-state">该课程暂无可见资料。</p>';
      const upload = data.can_manage
        ? uploadForm()
        : '<p class="hint">仅系统管理员或本课程授课教师可以上传、审核或下架资料。</p>';
      return toolbar + upload + list;
    },
    after(target) {
      const select = target.querySelector('#doc-course-select');
      if (select) {
        select.addEventListener('change', function () {
          selectedCourseId = select.value;
          openDocumentId = null;
          core.refresh();
        });
      }
      const form = target.querySelector('#doc-upload-form');
      if (form) {
        form.addEventListener('submit', async function (event) {
          event.preventDefault();
          const body = {
            title: form.elements.title.value.trim(),
            doc_type: form.elements.doc_type.value,
            content: form.elements.content.value
          };
          try {
            await core.api('/courses/' + encodeURIComponent(selectedCourseId) + '/documents', {
              method: 'POST',
              body: body
            });
            core.toast('资料已提交，等待审核。');
            await core.refresh();
          } catch (error) {
            core.toast(error.message || '上传失败', { error: true });
          }
        });
      }
      const list = target.querySelector('.doc-list');
      if (list) {
        list.addEventListener('click', async function (event) {
          /* 各按钮/输入框有自己的动作；其他区域（标题、卡片空白、“查看正文/收起”）都用于展开/收起正文。 */
          if (event.target.closest('input, textarea, select, [data-doc-action], .doc-actions')) return;
          const item = event.target.closest('[data-doc-id]');
          if (!item) return;
          const documentId = item.getAttribute('data-doc-id');
          openDocumentId = String(openDocumentId) === String(documentId) ? null : String(documentId);
          await core.refresh();
        });
      }
      target.querySelectorAll('[data-doc-action]').forEach(function (button) {
        button.addEventListener('click', async function () {
          const action = button.getAttribute('data-doc-action');
          const documentId = button.getAttribute('data-doc-id');
          const reasonInput = target.querySelector('[data-reason-for="' + documentId + '"]');
          const reason = reasonInput ? reasonInput.value.trim() : '';
          try {
            if (action === 'retry') {
              await core.api('/documents/' + encodeURIComponent(documentId) + '/retry', { method: 'POST' });
            } else if (action === 'approve' || action === 'reject') {
              await core.api('/documents/' + encodeURIComponent(documentId) + '/review', {
                method: 'POST',
                body: { decision: action, reason: reason }
              });
            } else if (action === 'offline') {
              await core.api('/documents/' + encodeURIComponent(documentId) + '/offline', {
                method: 'POST',
                body: { reason: reason }
              });
            }
            openDocumentId = null;
            core.toast('操作已完成。');
            await core.refresh();
          } catch (error) {
            core.toast(error.message || '操作失败', { error: true });
          }
        });
      });
    }
  });
})(globalThis);
