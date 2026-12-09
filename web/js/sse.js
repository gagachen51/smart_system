/**
 * POST SSE 客户端：原生 EventSource 只支持 GET，故使用 fetch + ReadableStream。
 * 事件协议：references / delta / done / error。
 */

import { getToken } from './api.js';

export async function streamQa({ courseId, question, history = [], onEvent }) {
  const token = getToken();
  const res = await fetch(`/api/v1/courses/${encodeURIComponent(courseId)}/qa/stream`, {
    method: 'POST',
    headers: {
      'Content-Type': 'application/json',
      Accept: 'text/event-stream',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({ question, history }),
  });

  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    let code = 'HTTP_ERROR';
    try {
      const data = await res.json();
      if (data && data.error) { message = data.error.message || message; code = data.error.code || code; }
    } catch (_) { /* ignore non-json */ }
    throw Object.assign(new Error(message), { code, status: res.status });
  }
  if (!res.body) throw new Error('当前浏览器不支持流式响应');

  const reader = res.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';

  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, '\n');

    let idx;
    while ((idx = buffer.indexOf('\n\n')) >= 0) {
      const block = buffer.slice(0, idx);
      buffer = buffer.slice(idx + 2);
      const evt = parseBlock(block);
      if (evt) onEvent(evt);
    }
  }
}

function parseBlock(block) {
  let event = 'message';
  let id = '';
  const dataLines = [];
  for (const line of block.split('\n')) {
    if (!line || line.startsWith(':')) continue;
    const pos = line.indexOf(':');
    const field = pos >= 0 ? line.slice(0, pos) : line;
    let value = pos >= 0 ? line.slice(pos + 1) : '';
    if (value.startsWith(' ')) value = value.slice(1);
    if (field === 'event') event = value;
    else if (field === 'id') id = value;
    else if (field === 'data') dataLines.push(value);
  }
  if (!dataLines.length) return null;
  const raw = dataLines.join('\n');
  let data;
  try { data = JSON.parse(raw); } catch (_) { data = { text: raw }; }
  return { event, id, data };
}

/** D1~D2 前端 Mock：不依赖后端即可演示打字机与参考来源卡片。 */
export function mockQaStream(onEvent) {
  const citations = [
    {
      no: 1,
      chunk_id: 'C01-S02',
      doc_id: 1,
      doc_title: '软件工程-第3章-需求分析',
      chapter: '第 3 章',
      loc: '切片 2/7',
      snippet: '结构化分析方法使用数据流图（DFD）描述系统的加工与数据流动，配合数据字典对数据流、数据存储与加工逻辑进行规范化定义。',
      score: 0.72,
    },
  ];
  onEvent({ event: 'references', id: '1', data: { qa_id: 'Q-MOCK-001', citations, degraded: false } });

  const text = '需求分析阶段的核心产出是需求规格说明书，并用数据流图描述加工与数据流动。';
  let i = 0;
  const timer = setInterval(() => {
    if (i >= text.length) {
      clearInterval(timer);
      onEvent({
        event: 'done',
        id: '2',
        data: { qa_id: 'Q-MOCK-001', status: 'answered', quota_left: 19, ttft_ms: 180, total_ms: 1200, degraded: false, refusal: false },
      });
      return;
    }
    const step = Math.max(1, Math.ceil(text.length / 20));
    onEvent({ event: 'delta', id: '2', data: { text: text.slice(i, i + step) } });
    i += step;
  }, 45);

  return () => clearInterval(timer);
}
