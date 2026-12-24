let csrfToken: string | null = null;
let onUnauthorized: (() => void) | null = null;

export function setCsrf(token: string | null) {
  csrfToken = token;
}

export function setUnauthorizedHandler(handler: () => void) {
  onUnauthorized = handler;
}

export class ApiError extends Error {
  code: string;
  status: number;
  constructor(message: string, code = 'ERROR', status = 0) {
    super(message);
    this.code = code;
    this.status = status;
  }
}

function readCookie(name: string): string {
  const prefix = name + '=';
  const found = document.cookie.split('; ').find((part) => part.startsWith(prefix));
  return found ? decodeURIComponent(found.slice(prefix.length)) : '';
}

export async function api<T>(path: string, options: { method?: string; body?: unknown; signal?: AbortSignal } = {}): Promise<T> {
  const method = (options.method || 'GET').toUpperCase();
  const headers: Record<string, string> = { Accept: 'application/json' };
  if (options.body !== undefined) headers['Content-Type'] = 'application/json';
  if (method !== 'GET') headers['X-CSRF-Token'] = csrfToken || readCookie('app_csrf');
  const response = await fetch('/api' + path, {
    method,
    headers,
    credentials: 'same-origin',
    body: options.body === undefined ? undefined : JSON.stringify(options.body),
    signal: options.signal,
  });
  let payload: any = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (response.status === 401 && path !== '/auth/login') {
    if (onUnauthorized) onUnauthorized();
    throw new ApiError(payload?.error?.message || '请重新登录', 'UNAUTHENTICATED', 401);
  }
  if (!response.ok || payload?.ok === false) {
    const error = payload?.error || {};
    throw new ApiError(error.message || `请求失败（${response.status}）`, error.code || 'HTTP_ERROR', response.status);
  }
  return payload?.data as T;
}

export async function apiUpload<T>(path: string, formData: FormData): Promise<T> {
  const headers: Record<string, string> = {
    Accept: 'application/json',
    'X-CSRF-Token': csrfToken || readCookie('app_csrf'),
  };
  const response = await fetch('/api' + path, {
    method: 'POST',
    headers,
    credentials: 'same-origin',
    body: formData,
  });
  let payload: any = null;
  try {
    payload = await response.json();
  } catch {
    payload = null;
  }
  if (response.status === 401) {
    if (onUnauthorized) onUnauthorized();
    throw new ApiError(payload?.error?.message || '请重新登录', 'UNAUTHENTICATED', 401);
  }
  if (!response.ok || payload?.ok === false) {
    const error = payload?.error || {};
    throw new ApiError(error.message || `请求失败（${response.status}）`, error.code || 'HTTP_ERROR', response.status);
  }
  return payload?.data as T;
}

export interface StreamHandlers {
  onMeta?: (data: any) => void;
  onDelta?: (content: string) => void;
  onDone?: (data: any) => void;
  onError?: (message: string) => void;
}

export async function streamChat(
  conversationId: number,
  content: string,
  handlers: StreamHandlers,
  signal?: AbortSignal,
  attachmentIds?: number[],
): Promise<void> {
  const headers: Record<string, string> = {
    'Content-Type': 'application/json',
    Accept: 'text/event-stream',
    'X-CSRF-Token': csrfToken || readCookie('app_csrf'),
  };
  let response: Response;
  try {
    response = await fetch(`/api/conversations/${conversationId}/messages/stream`, {
      method: 'POST',
      headers,
      credentials: 'same-origin',
      body: JSON.stringify({ content, attachment_ids: attachmentIds || [] }),
      signal,
    });
  } catch (err: any) {
    if (err?.name === 'AbortError') return;
    throw new ApiError('无法连接服务器，请检查网络后重试');
  }
  if (response.status === 401) {
    if (onUnauthorized) onUnauthorized();
    throw new ApiError('请重新登录', 'UNAUTHENTICATED', 401);
  }
  if (!response.ok || !response.body) {
    let detail = '';
    try {
      const payload = await response.json();
      detail = payload?.error?.message || '';
    } catch {
      detail = '';
    }
    throw new ApiError(detail || `请求失败（${response.status}）`, 'STREAM_ERROR', response.status);
  }
  const reader = response.body.getReader();
  const decoder = new TextDecoder('utf-8');
  let buffer = '';
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let splitIndex = buffer.indexOf('\n\n');
      while (splitIndex >= 0) {
        const block = buffer.slice(0, splitIndex);
        buffer = buffer.slice(splitIndex + 2);
        splitIndex = buffer.indexOf('\n\n');
        let event = 'message';
        let dataText = '';
        for (const line of block.split('\n')) {
          if (line.startsWith('event:')) event = line.slice(6).trim();
          else if (line.startsWith('data:')) dataText += line.slice(5).trim();
        }
        if (!dataText) continue;
        let data: any;
        try {
          data = JSON.parse(dataText);
        } catch {
          continue;
        }
        if (event === 'meta') handlers.onMeta?.(data);
        else if (event === 'delta') handlers.onDelta?.(data.content || '');
        else if (event === 'done') handlers.onDone?.(data);
        else if (event === 'error') handlers.onError?.(data.message || '生成失败');
      }
    }
  } catch (err: any) {
    if (err?.name === 'AbortError') return;
    throw err;
  }
}
