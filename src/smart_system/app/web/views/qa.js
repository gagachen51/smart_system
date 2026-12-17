/* 经典脚本：检索与问答视图（阶段 4）。
 * 检索/问答的可见性、结果上限与拒答阈值全部由服务端判定；页面只展示结果与引用卡片。
 */
(function (root) {
  'use strict';

  const core = root.SEApp.core;
  let selectedCourseId = null;
  let lastSearch = null;
  let lastAnswer = null;

  function optionList(courses, selected) {
    return courses.map(function (course) {
      const value = String(course.id);
      return '<option value="' + core.esc(value) + '"' +
        (String(selected) === value ? ' selected' : '') + '>' +
        core.esc(course.code + ' · ' + course.name) + '</option>';
    }).join('');
  }

  function searchBlock() {
    if (!lastSearch) return '';
    const hits = lastSearch.hits || [];
    if (hits.length === 0) {
      return '<p class="card empty-state">没有命中任何已发布资料的片段。</p>';
    }
    return '<section class="card search-results"><h3>检索结果（' + hits.length + ' 条）</h3>' +
      '<ol class="hit-list">' + hits.map(function (hit) {
        return '<li class="hit"><div class="hit-head"><strong>' + core.esc(hit.document_title) +
          '</strong><span class="score">相关度 ' + Number(hit.score).toFixed(2) + '</span></div>' +
          '<p>' + core.esc(hit.snippet) + '</p></li>';
      }).join('') + '</ol></section>';
  }

  function answerBlock() {
    if (!lastAnswer) return '';
    const refused = Boolean(lastAnswer.refused);
    const citations = lastAnswer.citations || [];
    const sources = refused
      ? ''
      : '<h3>参考来源</h3><ol class="citation-list">' + citations.map(function (item) {
        return '<li class="citation"><div class="hit-head"><strong>' +
          core.esc(item.document_title) + '</strong><span class="score">相关度 ' +
          Number(item.score).toFixed(2) + '</span></div><p>' + core.esc(item.snippet) + '</p></li>';
      }).join('') + '</ol>';
    return '<section class="card qa-answer' + (refused ? ' refused' : '') + '">' +
      '<p class="qa-question">问：' + core.esc(lastAnswer.question) + '</p>' +
      '<p class="qa-text">' + core.esc(lastAnswer.answer) + '</p>' + sources + '</section>';
  }

  core.registerView('qa', {
    title: '检索与问答',
    navLabel: '检索问答',
    async render() {
      const catalog = await core.api('/courses');
      const courses = catalog.courses || [];
      if (courses.length === 0) {
        return '<p class="card empty-state">暂无可见课程，无法检索或提问。</p>';
      }
      if (selectedCourseId === null || !courses.some(function (course) {
        return String(course.id) === String(selectedCourseId);
      })) {
        selectedCourseId = courses[0].id;
      }
      const toolbar = '<div class="toolbar"><label>课程<select id="qa-course-select">' +
        optionList(courses, selectedCourseId) + '</select></label></div>';
      const searchForm = '<form id="search-form" class="card search-form">' +
        '<h3>资料检索</h3>' +
        '<div class="form-row"><label>关键词<input name="q" maxlength="200" required></label>' +
        '<button class="button primary" type="submit">检索</button></div>' +
        '<p class="hint">只检索当前课程已发布资料的片段，默认返回相关度最高的前 5 条。</p></form>';
      const askForm = '<form id="ask-form" class="card ask-form">' +
        '<h3>课程提问</h3>' +
        '<label>问题<textarea name="question" rows="3" maxlength="500" required></textarea></label>' +
        '<button class="button primary" type="submit">提问</button>' +
        '<p class="hint">回答只引用当前课程已发布资料；没有足够依据时系统会拒答并说明原因。</p></form>';
      return toolbar + searchForm + askForm + searchBlock() + answerBlock();
    },
    after(target) {
      const select = target.querySelector('#qa-course-select');
      if (select) {
        select.addEventListener('change', function () {
          selectedCourseId = select.value;
          lastSearch = null;
          lastAnswer = null;
          core.refresh();
        });
      }
      const searchForm = target.querySelector('#search-form');
      if (searchForm) {
        searchForm.addEventListener('submit', async function (event) {
          event.preventDefault();
          try {
            lastSearch = await core.api('/courses/' + encodeURIComponent(selectedCourseId) + '/search', {
              params: { q: searchForm.elements.q.value.trim() }
            });
            lastAnswer = null;
            await core.refresh();
          } catch (error) {
            core.toast(error.message || '检索失败', { error: true });
          }
        });
      }
      const askForm = target.querySelector('#ask-form');
      if (askForm) {
        askForm.addEventListener('submit', async function (event) {
          event.preventDefault();
          try {
            lastAnswer = await core.api('/courses/' + encodeURIComponent(selectedCourseId) + '/qa', {
              method: 'POST',
              body: { question: askForm.elements.question.value.trim() }
            });
            lastSearch = null;
            await core.refresh();
          } catch (error) {
            core.toast(error.message || '提问失败', { error: true });
          }
        });
      }
    }
  });
})(globalThis);
