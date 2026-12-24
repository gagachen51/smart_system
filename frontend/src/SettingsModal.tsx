import { useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Check, KeyRound, Plus, RefreshCw, Sparkles, Trash2, X, Zap } from 'lucide-react';
import { api } from './api';
import type { Provider } from './types';

type Kind = 'chat' | 'embedding' | 'rerank';

interface Preset {
  label: string;
  base_url: string;
  model: string;
  provider_type?: string;
}

const PRESETS: Record<Kind, Preset[]> = {
  chat: [
    { label: 'DeepSeek', base_url: 'https://api.deepseek.com/v1', model: 'deepseek-chat' },
    { label: 'OpenAI', base_url: 'https://api.openai.com/v1', model: 'gpt-4o' },
    { label: '通义千问（百炼）', base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1', model: 'qwen-plus' },
    { label: '智谱 GLM', base_url: 'https://open.bigmodel.cn/api/paas/v4', model: 'glm-4-plus' },
    { label: 'Kimi（Moonshot）', base_url: 'https://api.moonshot.cn/v1', model: 'moonshot-v1-8k' },
    { label: 'SiliconFlow', base_url: 'https://api.siliconflow.cn/v1', model: 'deepseek-ai/DeepSeek-V3' },
    { label: 'Ollama 本地', base_url: 'http://127.0.0.1:11434/v1', model: 'qwen2.5:7b' },
    { label: '自定义兼容接口', base_url: '', model: '' },
  ],
  embedding: [
    { label: 'SiliconFlow · BGE-M3', base_url: 'https://api.siliconflow.cn/v1', model: 'BAAI/bge-m3' },
    { label: '通义百炼 Embedding', base_url: 'https://dashscope.aliyuncs.com/compatible-mode/v1', model: 'text-embedding-v3' },
    { label: 'OpenAI Embedding', base_url: 'https://api.openai.com/v1', model: 'text-embedding-3-small' },
    { label: 'Ollama 本地 · bge-m3', base_url: 'http://127.0.0.1:11434/v1', model: 'bge-m3' },
    { label: '自定义兼容接口', base_url: '', model: '' },
  ],
  rerank: [
    { label: 'SiliconFlow · BGE-Reranker', base_url: 'https://api.siliconflow.cn/v1', model: 'BAAI/bge-reranker-v2-m3' },
    { label: '自定义 Rerank 接口', base_url: '', model: '' },
  ],
};

const KIND_LABEL: Record<Kind, string> = { chat: '对话模型', embedding: '向量模型', rerank: '重排模型' };
const KIND_DESC: Record<Kind, string> = {
  chat: '负责生成回答（OpenAI 兼容 /chat/completions）',
  embedding: '负责把课程资料和问题转成向量，RAG 语义检索必需（/embeddings）；平台默认可用，个人配置可覆盖',
  rerank: '可选增强：按问题相关性精排召回结果（/rerank）；平台默认可用，个人配置可覆盖',
};

interface FormState {
  id?: number;
  name: string;
  kind: Kind;
  base_url: string;
  api_key: string;
  model: string;
  temperature: string;
  is_default: boolean;
}

function emptyForm(kind: Kind): FormState {
  const preset = PRESETS[kind][0];
  return {
    name: preset.label,
    kind,
    base_url: preset.base_url,
    api_key: '',
    model: preset.model,
    temperature: '',
    is_default: false,
  };
}

export default function SettingsModal({
  open,
  onClose,
  onToast,
  onChanged,
}: {
  open: boolean;
  onClose: () => void;
  onToast: (message: string, error?: boolean) => void;
  onChanged: () => void;
}) {
  const [kind, setKind] = useState<Kind>('chat');
  const [providers, setProviders] = useState<Provider[]>([]);
  const [platformDefaults, setPlatformDefaults] = useState<
    Record<string, { available: boolean; name?: string; model?: string }>
  >({});
  const [loading, setLoading] = useState(false);
  const [form, setForm] = useState<FormState | null>(null);
  const [presetIndex, setPresetIndex] = useState(0);
  const [busy, setBusy] = useState<string>('');
  const [testResult, setTestResult] = useState<Record<number, string>>({});

  const load = async () => {
    setLoading(true);
    try {
      const data = await api<{
        providers: Provider[];
        platform_defaults?: Record<string, { available: boolean; name?: string; model?: string }>;
      }>('/settings/providers');
      setProviders(data.providers);
      setPlatformDefaults(data.platform_defaults || {});
    } catch (err: any) {
      onToast(err.message || '加载模型配置失败', true);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (open) {
      load();
      setForm(null);
    }
  }, [open]);

  const filtered = useMemo(() => providers.filter((item) => item.kind === kind), [providers, kind]);

  const startCreate = (targetKind: Kind = kind) => {
    setKind(targetKind);
    setPresetIndex(0);
    setForm(emptyForm(targetKind));
  };

  const startEdit = (provider: Provider) => {
    setKind(provider.kind);
    setPresetIndex(-1);
    setForm({
      id: provider.id,
      name: provider.name,
      kind: provider.kind,
      base_url: provider.base_url,
      api_key: '',
      model: provider.model,
      temperature: provider.extra?.temperature != null ? String(provider.extra.temperature) : '',
      is_default: provider.is_default,
    });
  };

  const applyPreset = (index: number) => {
    setPresetIndex(index);
    const preset = PRESETS[kind][index];
    if (!preset) return;
    setForm((prev) =>
      prev
        ? {
            ...prev,
            name: preset.label,
            base_url: preset.base_url || prev.base_url,
            model: preset.model || prev.model,
          }
        : prev,
    );
  };

  const save = async () => {
    if (!form) return;
    if (!form.name.trim() || !form.base_url.trim() || !form.model.trim()) {
      onToast('请填写名称、Base URL 和模型名称', true);
      return;
    }
    setBusy('save');
    try {
      const extra: Record<string, unknown> = {};
      if (form.temperature.trim() !== '') extra.temperature = Number(form.temperature);
      const payload: Record<string, unknown> = {
        name: form.name.trim(),
        kind: form.kind,
        provider_type: form.kind === 'rerank' ? 'rerank_http' : 'openai_compatible',
        base_url: form.base_url.trim(),
        model: form.model.trim(),
        extra,
        is_default: form.is_default,
      };
      if (form.api_key.trim()) payload.api_key = form.api_key.trim();
      if (form.id) {
        await api(`/settings/providers/${form.id}`, { method: 'PUT', body: payload });
        onToast('模型配置已更新');
      } else {
        await api('/settings/providers', { method: 'POST', body: payload });
        onToast('模型配置已添加');
      }
      setForm(null);
      await load();
      onChanged();
    } catch (err: any) {
      onToast(err.message || '保存失败', true);
    } finally {
      setBusy('');
    }
  };

  const remove = async (provider: Provider) => {
    if (!window.confirm(`确定删除模型配置「${provider.name}」吗？`)) return;
    setBusy('delete-' + provider.id);
    try {
      await api(`/settings/providers/${provider.id}`, { method: 'DELETE' });
      onToast('已删除');
      await load();
      onChanged();
    } catch (err: any) {
      onToast(err.message || '删除失败', true);
    } finally {
      setBusy('');
    }
  };

  const setDefault = async (provider: Provider) => {
    setBusy('default-' + provider.id);
    try {
      await api(`/settings/providers/${provider.id}`, { method: 'PUT', body: { is_default: true } });
      onToast(`「${provider.name}」已设为默认${KIND_LABEL[provider.kind]}`);
      await load();
      onChanged();
    } catch (err: any) {
      onToast(err.message || '设置失败', true);
    } finally {
      setBusy('');
    }
  };

  const test = async (provider: Provider) => {
    setBusy('test-' + provider.id);
    try {
      const result = await api<{ latency_ms: number; dim?: number; reply_preview?: string }>(
        `/settings/providers/${provider.id}/test`,
        { method: 'POST' },
      );
      const message =
        `连接成功 · ${result.latency_ms}ms` + (result.dim ? ` · 向量维度 ${result.dim}` : '');
      setTestResult((prev) => ({ ...prev, [provider.id]: message }));
      onToast(message);
    } catch (err: any) {
      const message = err.message || '连接失败';
      setTestResult((prev) => ({ ...prev, [provider.id]: '✗ ' + message }));
      onToast(message, true);
    } finally {
      setBusy('');
    }
  };

  return (
    <AnimatePresence>
      {open && (
        <motion.div className="modal-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
          <motion.div
            className="modal-panel wide"
            data-tour="settings-panel"
            initial={{ y: 24, opacity: 0, scale: 0.98 }}
            animate={{ y: 0, opacity: 1, scale: 1 }}
            exit={{ y: 16, opacity: 0, scale: 0.98 }}
            transition={{ type: 'spring', damping: 24, stiffness: 280 }}
            onClick={(event) => event.stopPropagation()}
          >
            <div className="modal-head">
              <div>
                <h2>模型服务设置</h2>
                <p className="modal-sub">配置对话 / 向量 / 重排模型服务（支持主流厂商与任意兼容接口）</p>
              </div>
              <button className="icon-btn" onClick={onClose} aria-label="关闭">
                <X size={18} />
              </button>
            </div>

            <div className="kind-tabs">
              {(['chat', 'embedding', 'rerank'] as Kind[]).map((item) => (
                <button
                  key={item}
                  className={'kind-tab' + (kind === item ? ' active' : '')}
                  onClick={() => {
                    setKind(item);
                    setForm(null);
                  }}
                >
                  {KIND_LABEL[item]}
                  <span className="count">{providers.filter((p) => p.kind === item).length}</span>
                </button>
              ))}
            </div>
            <p className="kind-desc">{KIND_DESC[kind]}</p>

            {kind !== 'chat' && platformDefaults[kind]?.available ? (
              <div className="platform-default-hint">
                <Sparkles size={15} />
                <div>
                  <strong>
                    平台已提供默认{KIND_LABEL[kind]}：{platformDefaults[kind].name} · {platformDefaults[kind].model}
                  </strong>
                  <span>
                    无需配置即可直接使用；在下方添加你自己的服务并设为默认后会覆盖平台默认（个人配置优先）。
                  </span>
                </div>
              </div>
            ) : kind !== 'chat' ? (
              <div className="platform-default-hint muted">
                <Sparkles size={15} />
                <div>
                  <strong>平台暂未提供默认{KIND_LABEL[kind]}</strong>
                  <span>请在下方添加一个{KIND_LABEL[kind]}，或使用本地 Ollama 等兼容接口。</span>
                </div>
              </div>
            ) : (
              <div className="platform-default-hint chat">
                <Sparkles size={15} />
                <div>
                  <strong>对话模型由你自己接入</strong>
                  <span>选一个预设并填入 API Key 即可；平台已提供免费的向量 / 重排默认模型，无需单独配置。</span>
                </div>
              </div>
            )}

            {loading ? (
              <div className="loading-line">正在读取模型配置…</div>
            ) : (
              <div className="provider-list">
                {filtered.length === 0 && (
                  <div className="empty-card">
                    <KeyRound size={26} />
                    <p>还没有配置{KIND_LABEL[kind]}</p>
                    <button className="btn primary" onClick={() => startCreate(kind)}>
                      <Plus size={16} /> 添加{KIND_LABEL[kind]}
                    </button>
                  </div>
                )}
                {filtered.map((provider) => (
                  <motion.div key={provider.id} layout className="provider-card">
                    <div className="provider-main">
                      <div className="provider-title">
                        <span className="provider-name">{provider.name}</span>
                        {provider.is_default && (
                          <span className="badge green">
                            <Check size={12} /> 默认
                          </span>
                        )}
                      </div>
                      <div className="provider-meta">
                        <span>{provider.model}</span>
                        <span className="url">{provider.base_url}</span>
                        {provider.has_api_key && <span className="key-hint">{provider.api_key_hint}</span>}
                      </div>
                      {testResult[provider.id] && (
                        <div className={'test-result' + (testResult[provider.id].startsWith('✗') ? ' fail' : '')}>
                          {testResult[provider.id]}
                        </div>
                      )}
                    </div>
                    <div className="provider-actions">
                      <button className="btn ghost sm" disabled={busy === 'test-' + provider.id} onClick={() => test(provider)}>
                        <Zap size={14} /> {busy === 'test-' + provider.id ? '测试中…' : '测试连接'}
                      </button>
                      {!provider.is_default && (
                        <button className="btn ghost sm" disabled={busy === 'default-' + provider.id} onClick={() => setDefault(provider)}>
                          设为默认
                        </button>
                      )}
                      <button className="btn ghost sm" onClick={() => startEdit(provider)}>
                        编辑
                      </button>
                      <button className="btn danger sm" disabled={busy === 'delete-' + provider.id} onClick={() => remove(provider)}>
                        <Trash2 size={14} />
                      </button>
                    </div>
                  </motion.div>
                ))}
              </div>
            )}

            {form && (
              <motion.div className="provider-form" initial={{ opacity: 0, y: 10 }} animate={{ opacity: 1, y: 0 }}>
                <div className="form-title">
                  {form.id ? '编辑模型配置' : `添加${KIND_LABEL[form.kind]}`}
                  <span className="badge">{KIND_LABEL[form.kind]}</span>
                </div>
                {!form.id && (
                  <label className="field">
                    <span>服务商预设</span>
                    <select value={presetIndex} onChange={(event) => applyPreset(Number(event.target.value))}>
                      {PRESETS[form.kind].map((preset, index) => (
                        <option key={preset.label} value={index}>
                          {preset.label}
                        </option>
                      ))}
                    </select>
                  </label>
                )}
                <div className="form-grid two">
                  <label className="field">
                    <span>配置名称</span>
                    <input value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} placeholder="例如：我的 DeepSeek" />
                  </label>
                  <label className="field">
                    <span>模型名称</span>
                    <input value={form.model} onChange={(e) => setForm({ ...form, model: e.target.value })} placeholder="deepseek-chat" />
                  </label>
                </div>
                <label className="field">
                  <span>Base URL</span>
                  <input
                    value={form.base_url}
                    onChange={(e) => setForm({ ...form, base_url: e.target.value })}
                    placeholder="https://api.example.com/v1"
                  />
                </label>
                <div className="form-grid two">
                  <label className="field">
                    <span>API Key {form.id && <em className="muted">（留空表示不修改）</em>}</span>
                    <input
                      type="password"
                      autoComplete="off"
                      value={form.api_key}
                      onChange={(e) => setForm({ ...form, api_key: e.target.value })}
                      placeholder="sk-..."
                    />
                  </label>
                  {form.kind === 'chat' && (
                    <label className="field">
                      <span>温度 temperature <em className="muted">（可选，默认 0.3）</em></span>
                      <input
                        type="number"
                        step="0.1"
                        min="0"
                        max="2"
                        value={form.temperature}
                        onChange={(e) => setForm({ ...form, temperature: e.target.value })}
                        placeholder="0.3"
                      />
                    </label>
                  )}
                </div>
                <label className="check-row">
                  <input
                    type="checkbox"
                    checked={form.is_default}
                    onChange={(e) => setForm({ ...form, is_default: e.target.checked })}
                  />
                  <span>设为默认{KIND_LABEL[form.kind]}</span>
                </label>
                <div className="form-actions">
                  <button className="btn ghost" onClick={() => setForm(null)}>
                    取消
                  </button>
                  <button className="btn primary" disabled={busy === 'save'} onClick={save}>
                    {busy === 'save' ? '保存中…' : '保存配置'}
                  </button>
                </div>
              </motion.div>
            )}

            {!form && filtered.length > 0 && (
              <div className="modal-foot">
                <button className="btn primary" onClick={() => startCreate(kind)}>
                  <Plus size={16} /> 添加{KIND_LABEL[kind]}
                </button>
                <button className="btn ghost" onClick={load} disabled={loading}>
                  <RefreshCw size={14} /> 刷新
                </button>
              </div>
            )}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
