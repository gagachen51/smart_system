/**
 * Sprint 1 前端入口：登录、检索、SSE 问答、参考来源卡片。
 * D1~D2 可用 ?mock=1 演示，无需后端。
 */

import { login as apiLogin, me as apiMe, search as apiSearch } from './api.js';
import { mockQaStream, streamQa } from './sse.js';
import { setUser, store } from './store.js';

const el = (id) => document.getElementById(id);

function toast(message) {
  const node = el('toast');
  node.textContent = message;
  node.hidden = false;
  clearTimeout(toast._timer);
  toast._timer = setTimeout(() => { node.hidden = true; }, 2600);
}

function renderUser(user) {
  el('user-box').textContent = user
    ? `${user.display_name || user.account || '用户'}（${user.role || '未知角色'}）`
    : '未登录';
}

function clearAnswer() {
  el('answer').textContent = '';
  el('citations').replaceChildren();
  el('qa-status').textContent = '';
}

function renderCitations(citations) {
  const box = el('citations');
  box.replaceChildren();
  for (const c of citations || []) {
    const card = document.createElement('div');
    card.className = 'card-item';

    const title = document.createElement('div');
    title.innerHTML = `<b>[${c.no}] 《${escapeHtml(c.doc_title)}》</b><span class="badge">相似度 ${Number(c.score || 0).toFixed(2)}</span>`;
    const meta = document.createElement('div');
    meta.className = 'meta';
    meta.textContent = `${c.chapter || ''} · ${c.loc || ''} · ${c.chunk_id || ''}`;
    const snippet = document.createElement('div');
    snippet.textContent = c.snippet || '';

    card.append(title, meta, snippet);
    box.append(card);
  }
}

function escapeHtml(value) {
  return String(value ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;')
    .replace(/"/g, '&quot;');
}

async function handleLogin() {
  const account = el('account').value.trim();
  const password = el('password').value;
  if (!account || !password) return toast('请输入账号与密码');
  try {
    const data = await apiLogin(account, password);
    setUser(data.user);
    renderUser(data.user);
    toast('登录成功');
    if (!store.mockMode) {
      try { const me = await apiMe(); setUser(me); renderUser(me); } catch (_) { /* token 已足够 */ }
    }
  } catch (err) {
    toast(`${err.code || '登录失败'}：${err.message}`);
  }
}

async function handleSearch() {
  const courseId = el('course').value;
  const query = el('query').value.trim();
  if (!query) return toast('请输入关键词');
  const box = el('search-results');
  box.replaceChildren();
  if (store.mockMode) {
    const card = document.createElement('div');
    card.className = 'card-item';
    card.innerHTML = '<b>《软件工程-第3章-需求分析》</b><span class="badge">Mock 命中</span><div class="meta">第 3 章 · 切片 2/7 · C01-S02</div><div>结构化分析方法使用数据流图（DFD）描述系统的加工与数据流动……</div>';
    box.append(card);
    return;
  }
  try {
    const data = await apiSearch(courseId, query);
    for (const hit of data.items || []) {
      const card = document.createElement('div');
      card.className = 'card-item';
      card.innerHTML = `<b>《${escapeHtml(hit.doc_title)}》</b><span class="badge">相似度 ${Number(hit.score || 0).toFixed(2)}</span>`
        + `<div class="meta">${escapeHtml(hit.chapter || '')} · ${escapeHtml(hit.loc || '')} · ${escapeHtml(hit.chunk_id || '')}</div>`
        + `<div>${escapeHtml(hit.snippet || '')}</div>`;
      box.append(card);
    }
    if (!box.children.length) box.innerHTML = '<div class="hint">未命中，可更换关键词。</div>';
  } catch (err) {
    toast(`${err.code || '检索失败'}：${err.message}`);
  }
}

async function handleAsk() {
  const courseId = el('course').value;
  const question = el('question').value.trim();
  if (!question) return toast('请输入问题');
  if (question.length > 1000) return toast('问题超过 1000 字（BR-04）');

  clearAnswer();
  el('btn-ask').disabled = true;
  el('qa-status').textContent = '正在检索并生成…';

  const onEvent = ({ event, data }) => {
    if (event === 'references') {
      renderCitations(data.citations || []);
      el('qa-status').textContent = data.degraded ? '生成服务降级：仅展示原文片段' : '已检索到参考来源，正在生成…';
    } else if (event === 'delta') {
      el('answer').textContent += data.text || '';
    } else if (event === 'done') {
      el('btn-ask').disabled = false;
      if (data.refusal) {
        el('qa-status').textContent = `已拒答（BR-02）· 剩余配额 ${data.quota_left ?? '-'}`;
        el('answer').textContent = data.suggestion || '未在课程资料中找到依据。';
      } else {
        el('qa-status').textContent = `完成 · TTFT ${data.ttft_ms ?? '-'}ms · 总耗时 ${data.total_ms ?? '-'}ms · 剩余配额 ${data.quota_left ?? '-'}`;
      }
    } else if (event === 'error') {
      el('btn-ask').disabled = false;
      el('qa-status').textContent = `流式错误：${data.code || 'ERROR'}`;
      toast(data.message || '流式响应失败');
    }
  };

  try {
    if (store.mockMode) {
      mockQaStream(onEvent);
    } else {
      await streamQa({
        courseId,
        question,
        history: [],
        onEvent,
      });
    }
  } catch (err) {
    el('btn-ask').disabled = false;
    el('qa-status').textContent = `请求失败：${err.code || 'ERROR'}`;
    toast(err.message || '请求失败');
  }
}

function boot() {
  el('btn-login').addEventListener('click', handleLogin);
  el('btn-search').addEventListener('click', handleSearch);
  el('btn-ask').addEventListener('click', handleAsk);
  el('course').addEventListener('change', (e) => { store.courseId = e.target.value; });
  if (store.mockMode) toast('Mock 模式：无需后端，可直接演示 SSE 打字机');
}

boot();
