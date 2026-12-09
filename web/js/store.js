/** 页面轻量状态：不引入框架，只保留登录态与当前课程。 */

export const store = {
  user: null,
  courseId: 'C001',
  token: sessionStorage.getItem('course_qa_token') || '',
  mockMode: new URLSearchParams(location.search).get('mock') === '1',
};

export function setUser(user) {
  store.user = user;
}
