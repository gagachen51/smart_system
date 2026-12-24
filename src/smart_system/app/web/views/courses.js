(function (root) {
  'use strict';

  const core = root.SEApp.core;

  core.registerView('courses', {
    title: '课程列表',
    navLabel: '课程列表',
    async render() {
      const data = await core.api('/courses');
      if (data.courses.length === 0) {
        return '<p class="card empty-state">暂无可见课程。</p>';
      }

      const cards = data.courses.map(function (course) {
        const access = course.visibility === 'public' ? '公开课程' : '成员课程';
        const schedule = course.schedule
          ? '<p class="course-term">上课时间：' + core.esc(course.schedule) + '</p>'
          : '';
        return '<li class="card course-card">' +
          '<div class="course-meta"><span class="course-code">' + core.esc(course.code) +
          '</span><span class="pill">' + access + '</span></div>' +
          '<h2>' + core.esc(course.name) + '</h2>' +
          '<p class="course-term">' + core.esc(course.term) + '</p>' +
          schedule + '</li>';
      });
      return '<p class="course-count">' + data.courses.length + ' 门可见课程</p>' +
        '<ul class="course-grid">' + cards.join('') + '</ul>';
    }
  });
})(globalThis);
