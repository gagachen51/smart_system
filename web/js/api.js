/**
 * REST API 客户端（原生 ES Modules）。
 * 契约源：docs/api/openapi.yaml；D1 先覆盖 login/search，后续按模块扩展。
 */

const API_BASE = '/api/v1';
const TOKEN_KEY = 'course_qa_token';

export function getToken() {
  return sessionStorage.getItem(TOKEN_KEY) || '';
}

export function setToken(token) {
  if (token) sessionStorage.setItem(TOKEN_KEY, token);
  else sessionStorage.removeItem(TOKEN_KEY);
}

async function request(path, { method = 'GET', body, headers = {} } = {}) {
  const token = getToken();
  const res = await fetch(`${API_BASE}${path}`, {
    method,
    headers: {
      ...(body ? { 'Content-Type': 'application/json' } : {}),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
      ...headers,
    },
    body: body ? JSON.stringify(body) : undefined,
  });

  const text = await res.text();
  const data = text ? JSON.parse(text) : null;
  if (!res.ok) {
    const err = data && data.error ? data.error : { code: 'HTTP_ERROR', message: text || `HTTP ${res.status}` };
    throw Object.assign(new Error(err.message || '请求失败'), { code: err.code, rule: err.rule, status: res.status });
  }
  return data;
}

export async function login(account, password) {
  const data = await request('/auth/login', { method: 'POST', body: { account, password } });
  setToken(data.access_token);
  return data;
}

export async function me() {
  return request('/me');
}

export async function courses() {
  return request('/courses');
}

export async function search(courseId, query, options = {}) {
  const params = new URLSearchParams({ q: query, ...options });
  return request(`/courses/${encodeURIComponent(courseId)}/search?${params.toString()}`);
}

export async function chunkDetail(chunkId) {
  return request(`/chunks/${encodeURIComponent(chunkId)}`);
}

export { request };
