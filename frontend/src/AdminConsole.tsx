import { useCallback, useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  AlertCircle,
  ArrowUpRight,
  Ban,
  BookOpen,
  Bot,
  Check,
  CheckCircle2,
  Copy,
  Cpu,
  Database,
  HardDrive,
  KeyRound,
  LayoutDashboard,
  Loader2,
  LogOut,
  MessageSquare,
  Plus,
  RefreshCw,
  ScrollText,
  Search,
  Server,
  ShieldCheck,
  SlidersHorizontal,
  Users,
} from 'lucide-react';
import { api } from './api';
import type { User } from './types';

type Section = 'overview' | 'accounts' | 'knowledge' | 'models' | 'system' | 'audit';

interface AuditEvent {
  id: string;
  actor_id: string;
  actor_role: string;
  action: string;
  target_type: string;
  target_id: string;
  result: string;
  details: Record<string, unknown> | null;
  ip: string;
  created_at: string;
}

interface AdminAccount {
  account_id: string;
  role: string;
  display_name: string;
  status: string;
  must_change_password: boolean;
  created_at: string | null;
  updated_at: string | null;
  workspaces: number;
  conversations: number;
  messages: number;
  custom_courses: number;
}

interface Counts {
  accounts: number;
  active_accounts: number;
  disabled_accounts: number;
  students: number;
  teachers: number;
  admins: number;
  courses: number;
  documents: number;
  published_documents: number;
  custom_courses: number;
  workspaces: number;
  conversations: number;
  messages: number;
  timetable_entries: number;
  model_providers: number;
  audit_events: number;
}

interface Overview {
  counts: Counts;
  recent_audit: AuditEvent[];
  generated_at: string;
}

interface KnowledgeCourse {
  id: number;
  code: string;
  name: string;
  term: string;
  visibility: string;
  documents: number;
  published_documents: number;
  chunks: number;
  students: number;
  teachers: number;
}

interface KnowledgeCustomCourse {
  id: number;
  name: string;
  owner_id: string;
  owner_name: string;
  chunks: number;
  updated_at: string | null;
}

interface KnowledgeSnapshot {
  documents_by_status: Record<string, number>;
  chunks_total: number;
  published_chunks: number;
  note_chunks: number;
  custom_chunks: number;
  embedded_document_chunks: number;
  embedded_note_chunks: number;
  embedded_custom_chunks: number;
  custom_course_total: number;
  courses: KnowledgeCourse[];
  custom_courses: KnowledgeCustomCourse[];
}

interface ModelProviderRow {
  id: number;
  owner_id: string;
  owner_name: string;
  name: string;
  kind: string;
  provider_type: string;
  base_url: string;
  model: string;
  is_default: boolean;
  updated_at: string | null;
}

interface ModelsSnapshot {
  by_kind: Record<string, { providers: number; accounts: number }>;
  providers: ModelProviderRow[];
}

interface PlatformProviderConfig {
  kind: string;
  name: string;
  provider_type: string;
  base_url: string;
  model: string;
  enabled: boolean;
  has_api_key: boolean;
  api_key_hint: string;
  updated_at: string;
}

interface PlatformPreset {
  name: string;
  base_url: string;
  model: string;
  provider_type: string;
  note: string;
}

interface PlatformProvidersResponse {
  providers: Record<'embedding' | 'rerank', PlatformProviderConfig | null>;
  presets: Record<'embedding' | 'rerank', PlatformPreset>;
}

interface PlatformDraft {
  name: string;
  base_url: string;
  api_key: string;
  model: string;
  enabled: boolean;
}

interface SystemSnapshot {
  env: string;
  db: { size_bytes: number; journal_mode: string; schema_versions: Record<string, number> };
  vector_store: { mode: string; location: string };
  retrieval: {
    top_k: number | null;
    candidates: number | null;
    rerank_enabled: boolean;
    model_timeout_seconds: number | null;
  };
}

const ROLE_LABELS: Record<string, string> = {
  student: '学生',
  teacher: '教师',
  admin: '管理员',
  unassigned: '未分配',
};

const KIND_LABELS: Record<string, string> = {
  chat: '对话模型',
  embedding: '向量模型',
  rerank: '重排模型',
};

const DOC_STATUS_LABELS: Record<string, string> = {
  published: '已发布',
  pending_review: '待发布',
  uploaded: '待处理',
  processing: '解析中',
  rejected: '已驳回',
  offline: '已下架',
  process_failed: '解析失败',
};

const ACTION_LABELS: Record<string, string> = {
  'account.disable': '停用账号',
  'account.enable': '启用账号',
  'account.reset_password': '重置密码',
  'account.create': '创建账号',
  'course.create': '创建课程',
  'course.update': '更新课程',
  'workspace.create': '创建 Agent',
  'workspace.create_default': '初始化默认 Agent',
  'workspace.update': '更新 Agent',
  'onboarding.complete': '完成新手导览',
  'chat.message': '发送消息',
  'provider.create': '添加模型服务',
  'provider.delete': '删除模型服务',
};

const SECTION_META: Record<Section, { title: string; sub: string }> = {
  overview: {
    title: '平台概览',
    sub: '运维视角：账号、课程知识库、对话活动与近期操作。教学与问答都在学习端自助完成。',
  },
  accounts: {
    title: '账号管理',
    sub: '查看注册账号与学习活动，处置违规账号或帮助忘记密码的同学重置密码。',
  },
  knowledge: {
    title: '知识库运维',
    sub: '课程资料、切片和向量索引的覆盖情况；官方课程目录仅作内容兜底维护。',
  },
  models: {
    title: '模型与用量',
    sub: '用户自行接入的对话 / 向量 / 重排模型服务统计；只显示脱敏信息，永远不展示 API Key。',
  },
  system: {
    title: '系统状态',
    sub: '运行环境、SQLite、Qdrant 与检索参数快照，便于排查问题和部署核对。',
  },
  audit: {
    title: '审计日志',
    sub: '关键操作只追加、不可修改：账号处置、课程维护、Agent 与模型配置变更都有记录。',
  },
};

function actionLabel(action: string): string {
  return ACTION_LABELS[action] || action;
}

function actionTone(action: string): string {
  if (action.startsWith('account.')) return 'amber';
  if (action.startsWith('course.')) return 'green';
  if (action.startsWith('provider.')) return 'violet';
  if (action.startsWith('workspace.') || action.startsWith('chat.')) return 'blue';
  return 'slate';
}

function formatTime(value?: string | null): string {
  if (!value) return '—';
  return value.replace('T', ' ').slice(0, 16);
}

function formatBytes(bytes: number): string {
  if (!bytes || bytes < 1024) return `${bytes || 0} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function detailsSummary(event: AuditEvent): string {
  if (!event.details) return '';
  return Object.entries(event.details)
    .filter(([, value]) => value !== null && value !== undefined && value !== '')
    .map(([key, value]) => `${key}：${typeof value === 'object' ? JSON.stringify(value) : String(value)}`)
    .join(' · ')
    .slice(0, 110);
}

export default function AdminConsole({
  user,
  onLogout,
  showToast,
  toast,
}: {
  user: User;
  onLogout: () => void;
  showToast: (message: string, error?: boolean) => void;
  toast?: { message: string; error?: boolean } | null;
}) {
  const [section, setSection] = useState<Section>('overview');
  const [overview, setOverview] = useState<Overview | null>(null);
  const [accounts, setAccounts] = useState<AdminAccount[]>([]);
  const [knowledge, setKnowledge] = useState<KnowledgeSnapshot | null>(null);
  const [models, setModels] = useState<ModelsSnapshot | null>(null);
  const [systemInfo, setSystemInfo] = useState<SystemSnapshot | null>(null);
  const [platform, setPlatform] = useState<PlatformProvidersResponse | null>(null);
  const [platformDrafts, setPlatformDrafts] = useState<Record<'embedding' | 'rerank', PlatformDraft>>({
    embedding: { name: '', base_url: '', api_key: '', model: '', enabled: true },
    rerank: { name: '', base_url: '', api_key: '', model: '', enabled: true },
  });
  const [platformBusy, setPlatformBusy] = useState('');
  const [events, setEvents] = useState<AuditEvent[]>([]);
  const [loading, setLoading] = useState(false);
  const [accountQuery, setAccountQuery] = useState('');
  const [auditQuery, setAuditQuery] = useState('');
  const [resetResult, setResetResult] = useState<{ account_id: string; password: string } | null>(null);
  const [busyId, setBusyId] = useState('');
  const [courseForm, setCourseForm] = useState({
    code: '',
    name: '',
    term: '2026 秋',
    visibility: 'enrolled',
  });
  const [creatingCourse, setCreatingCourse] = useState(false);

  const loadAccounts = useCallback(async () => {
    const data = await api<{ accounts: AdminAccount[] }>('/admin/accounts');
    setAccounts(data.accounts);
  }, []);

  const loadCourses = useCallback(async () => {
    const data = await api<KnowledgeSnapshot>('/admin/knowledge');
    setKnowledge(data);
  }, []);

  const loadAudit = useCallback(async (query = '') => {
    const suffix = query.trim() ? `?limit=100&q=${encodeURIComponent(query.trim())}` : '?limit=100';
    const data = await api<{ events: AuditEvent[] }>(`/admin/audit${suffix}`);
    setEvents(data.events);
  }, []);

  const applyPlatform = useCallback((data: PlatformProvidersResponse) => {
    setPlatform(data);
    const draftFor = (kind: 'embedding' | 'rerank'): PlatformDraft => {
      const saved = data.providers[kind];
      const preset = data.presets[kind];
      return saved
        ? { name: saved.name, base_url: saved.base_url, api_key: '', model: saved.model, enabled: saved.enabled }
        : { name: preset.name, base_url: preset.base_url, api_key: '', model: preset.model, enabled: true };
    };
    setPlatformDrafts({ embedding: draftFor('embedding'), rerank: draftFor('rerank') });
  }, []);

  const loadPlatform = useCallback(async () => {
    const data = await api<PlatformProvidersResponse>('/admin/platform-providers');
    applyPlatform(data);
  }, [applyPlatform]);

  const refresh = useCallback(async () => {
    setLoading(true);
    try {
      if (section === 'overview') setOverview(await api<Overview>('/admin/overview'));
      else if (section === 'accounts') await loadAccounts();
      else if (section === 'knowledge') await loadCourses();
      else if (section === 'models') {
        setModels(await api<ModelsSnapshot>('/admin/models'));
        await loadPlatform();
      } else if (section === 'system') setSystemInfo(await api<SystemSnapshot>('/admin/system'));
      else await loadAudit(auditQuery);
    } catch (err: any) {
      if (err?.status !== 401) showToast(err.message || '加载后台数据失败', true);
    } finally {
      setLoading(false);
    }
  }, [section, auditQuery, loadAccounts, loadCourses, loadAudit, loadPlatform, showToast]);

  const updatePlatformDraft = (kind: 'embedding' | 'rerank', patch: Partial<PlatformDraft>) => {
    setPlatformDrafts((prev) => ({ ...prev, [kind]: { ...prev[kind], ...patch } }));
  };

  const savePlatform = async (kind: 'embedding' | 'rerank') => {
    const draft = platformDrafts[kind];
    if (!draft.name.trim() || !draft.base_url.trim() || !draft.model.trim()) {
      showToast('请填写服务名称、接口地址和模型名', true);
      return;
    }
    setPlatformBusy('save-' + kind);
    try {
      const body: Record<string, unknown> = {
        name: draft.name.trim(),
        base_url: draft.base_url.trim(),
        model: draft.model.trim(),
        enabled: draft.enabled,
      };
      if (draft.api_key.trim()) body.api_key = draft.api_key.trim();
      await api(`/admin/platform-providers/${kind}`, { method: 'PUT', body });
      showToast(kind === 'embedding' ? '平台默认向量模型已保存' : '平台默认重排模型已保存');
      await loadPlatform();
      setModels(await api<ModelsSnapshot>('/admin/models'));
    } catch (err: any) {
      showToast(err.message || '保存平台默认模型失败', true);
    } finally {
      setPlatformBusy('');
    }
  };

  const testPlatform = async (kind: 'embedding' | 'rerank') => {
    setPlatformBusy('test-' + kind);
    try {
      const result = await api<{ latency_ms: number; dim?: number }>(
        `/admin/platform-providers/${kind}/test`,
        { method: 'POST' },
      );
      showToast(
        `平台默认${kind === 'embedding' ? '向量' : '重排'}模型连接成功 · ${result.latency_ms}ms` +
          (result.dim ? ` · 维度 ${result.dim}` : ''),
      );
    } catch (err: any) {
      showToast(err.message || '连接测试失败', true);
    } finally {
      setPlatformBusy('');
    }
  };

  const removePlatform = async (kind: 'embedding' | 'rerank') => {
    if (!window.confirm(`移除平台默认${kind === 'embedding' ? '向量' : '重排'}模型后，未配置个人服务的用户将无法使用该环节。确定移除？`)) {
      return;
    }
    setPlatformBusy('remove-' + kind);
    try {
      await api(`/admin/platform-providers/${kind}`, { method: 'DELETE' });
      showToast('平台默认模型已移除');
      await loadPlatform();
      setModels(await api<ModelsSnapshot>('/admin/models'));
    } catch (err: any) {
      showToast(err.message || '移除失败', true);
    } finally {
      setPlatformBusy('');
    }
  };

  useEffect(() => {
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [section]);

  const filteredAccounts = useMemo(() => {
    const keyword = accountQuery.trim().toLowerCase();
    if (!keyword) return accounts;
    return accounts.filter((account) =>
      [account.account_id, account.display_name, ROLE_LABELS[account.role] || account.role, account.status]
        .join(' ')
        .toLowerCase()
        .includes(keyword),
    );
  }, [accounts, accountQuery]);

  const toggleAccountStatus = async (account: AdminAccount) => {
    const next = account.status === 'active' ? 'disabled' : 'active';
    if (next === 'disabled' && !window.confirm(`停用后「${account.account_id}」将无法登录，确定停用？`)) return;
    setBusyId(account.account_id);
    try {
      await api(`/admin/accounts/${encodeURIComponent(account.account_id)}/status`, {
        method: 'POST',
        body: { status: next },
      });
      showToast(next === 'disabled' ? '账号已停用' : '账号已启用');
      await loadAccounts();
    } catch (err: any) {
      showToast(err.message || '操作失败', true);
    } finally {
      setBusyId('');
    }
  };

  const resetPassword = async (account: AdminAccount) => {
    if (!window.confirm(`重置「${account.account_id}」的密码？原密码和登录状态会立即失效。`)) return;
    setBusyId(account.account_id);
    try {
      const data = await api<{ account_id: string; temporary_password: string; self: boolean }>(
        `/admin/accounts/${encodeURIComponent(account.account_id)}/reset-password`,
        { method: 'POST' },
      );
      setResetResult({ account_id: data.account_id, password: data.temporary_password });
      if (data.self) {
        window.setTimeout(() => onLogout(), 4000);
      }
      await loadAccounts();
    } catch (err: any) {
      showToast(err.message || '重置密码失败', true);
    } finally {
      setBusyId('');
    }
  };

  const copyText = async (text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      showToast('已复制临时密码');
    } catch {
      showToast('复制失败，请手动选择密码文本', true);
    }
  };

  const createCourse = async (event: React.FormEvent) => {
    event.preventDefault();
    const code = courseForm.code.trim();
    const name = courseForm.name.trim();
    const term = courseForm.term.trim();
    if (!code || !name || !term) {
      showToast('请填写课程代码、名称和学期', true);
      return;
    }
    setCreatingCourse(true);
    try {
      await api('/courses', {
        method: 'POST',
        body: { code, name, term, visibility: courseForm.visibility },
      });
      showToast('官方课程已创建');
      setCourseForm({ code: '', name: '', term, visibility: courseForm.visibility });
      await loadCourses();
    } catch (err: any) {
      showToast(err.message || '创建课程失败', true);
    } finally {
      setCreatingCourse(false);
    }
  };

  const toggleCourseVisibility = async (course: KnowledgeCourse) => {
    const next = course.visibility === 'public' ? 'enrolled' : 'public';
    setBusyId(`course-${course.id}`);
    try {
      await api(`/courses/${course.id}`, { method: 'PUT', body: { visibility: next } });
      showToast(next === 'public' ? '已设为公开课程' : '已设为仅选课可见');
      await loadCourses();
    } catch (err: any) {
      showToast(err.message || '更新课程失败', true);
    } finally {
      setBusyId('');
    }
  };

  const searchAudit = async (event: React.FormEvent) => {
    event.preventDefault();
    setLoading(true);
    try {
      await loadAudit(auditQuery);
    } catch (err: any) {
      showToast(err.message || '查询审计日志失败', true);
    } finally {
      setLoading(false);
    }
  };

  const meta = SECTION_META[section];
  const navItems: { id: Section; label: string; hint: string; icon: React.ReactNode }[] = [
    { id: 'overview', label: '平台概览', hint: '数据与动态', icon: <LayoutDashboard size={17} /> },
    { id: 'accounts', label: '账号管理', hint: '停用 / 重置密码', icon: <Users size={17} /> },
    { id: 'knowledge', label: '知识库运维', hint: '切片与向量覆盖', icon: <Database size={17} /> },
    { id: 'models', label: '模型与用量', hint: '接入统计（脱敏）', icon: <Cpu size={17} /> },
    { id: 'system', label: '系统状态', hint: '数据库 / 向量库', icon: <Server size={17} /> },
    { id: 'audit', label: '审计日志', hint: '操作记录', icon: <ScrollText size={17} /> },
  ];

  return (
    <div className="adm-app">
      <aside className="adm-side">
        <div className="adm-brand">
          <div className="adm-brand-mark">
            <ShieldCheck size={19} />
          </div>
          <div className="adm-brand-text">
            <strong>知课</strong>
            <span>运维后台</span>
          </div>
        </div>

        <nav className="adm-nav">
          {navItems.map((item) => (
            <button
              key={item.id}
              className={'adm-nav-btn' + (section === item.id ? ' active' : '')}
              onClick={() => setSection(item.id)}
            >
              <span className="adm-nav-icon">{item.icon}</span>
              <span className="adm-nav-text">
                <strong>{item.label}</strong>
                <small>{item.hint}</small>
              </span>
            </button>
          ))}
        </nav>

        <div className="adm-side-note">
          <div className="adm-side-note-head">
            <ShieldCheck size={13} /> 运维边界
          </div>
          <p>账号处置、知识库与索引巡检、模型接入统计、系统状态和审计。学习、选课、问答都由用户在学习端自助完成。</p>
        </div>

        <div className="adm-side-foot">
          <div className="adm-me">
            <div className="adm-me-avatar">{(user.id || 'A').slice(0, 1).toUpperCase()}</div>
            <div className="adm-me-text">
              <strong>{user.id}</strong>
              <span>运维管理员</span>
            </div>
          </div>
          <button className="adm-logout" onClick={onLogout} title="退出登录">
            <LogOut size={15} />
            <span>退出</span>
          </button>
        </div>
      </aside>

      <main className="adm-main">
        <header className="adm-top">
          <div>
            <span className="adm-kicker">Operations Console</span>
            <h1>{meta.title}</h1>
            <p>{meta.sub}</p>
          </div>
          <div className="adm-top-actions">
            <button className="adm-refresh" onClick={() => void refresh()} disabled={loading}>
              {loading ? <Loader2 size={14} className="spin" /> : <RefreshCw size={14} />}
              刷新
            </button>
          </div>
        </header>

        <div className="adm-body">
          {section === 'overview' && (
            <OverviewSection overview={overview} loading={loading} onGo={setSection} />
          )}

          {section === 'accounts' && (
            <section className="adm-panel">
              {resetResult && (
                <div className="adm-reset-banner">
                  <div className="adm-reset-icon">
                    <KeyRound size={19} />
                  </div>
                  <div className="adm-reset-body">
                    <strong>「{resetResult.account_id}」的临时密码（只展示一次）</strong>
                    <div className="adm-reset-code-row">
                      <code>{resetResult.password}</code>
                      <button className="adm-btn solid" onClick={() => void copyText(resetResult.password)}>
                        <Copy size={13} /> 复制密码
                      </button>
                    </div>
                    <span>账号原密码与登录状态已失效；本人首次登录后会被要求修改密码。</span>
                  </div>
                  <button className="adm-icon-close" onClick={() => setResetResult(null)} title="关闭">
                    ×
                  </button>
                </div>
              )}

              <div className="adm-panel-head">
                <div className="adm-panel-title">
                  <h2>全部账号</h2>
                  <span className="adm-pill-count">{accounts.length}</span>
                  <small>启用 {accounts.filter((a) => a.status === 'active').length} 个</small>
                </div>
                <label className="adm-search">
                  <Search size={15} />
                  <input
                    value={accountQuery}
                    onChange={(event) => setAccountQuery(event.target.value)}
                    placeholder="搜索账号、昵称或角色"
                  />
                </label>
              </div>

              <div className="adm-table-wrap">
                <table className="adm-table">
                  <thead>
                    <tr>
                      <th>账号</th>
                      <th>角色</th>
                      <th>状态</th>
                      <th>学习数据</th>
                      <th>注册时间</th>
                      <th className="align-right">操作</th>
                    </tr>
                  </thead>
                  <tbody>
                    {filteredAccounts.map((account) => (
                      <tr key={account.account_id}>
                        <td>
                          <div className="adm-account-cell">
                            <span className={'adm-avatar role-' + account.role}>
                              {(account.display_name || account.account_id || '?').slice(0, 1).toUpperCase()}
                            </span>
                            <div>
                              <strong>{account.account_id}</strong>
                              <small>
                                {account.display_name}
                                {account.must_change_password ? ' · 待改密' : ''}
                              </small>
                            </div>
                          </div>
                        </td>
                        <td>
                          <span className={'adm-role role-' + account.role}>
                            {ROLE_LABELS[account.role] || account.role}
                          </span>
                        </td>
                        <td>
                          <span className={'adm-status ' + (account.status === 'active' ? 'on' : 'off')}>
                            <i /> {account.status === 'active' ? '正常' : '已停用'}
                          </span>
                        </td>
                        <td>
                          <div className="adm-data-chips">
                            <span>{account.workspaces} Agent</span>
                            <span>{account.conversations} 会话</span>
                            <span>{account.messages} 消息</span>
                          </div>
                        </td>
                        <td className="adm-muted">{formatTime(account.created_at)}</td>
                        <td>
                          <div className="adm-row-actions">
                            <button
                              className={'adm-btn sm ' + (account.status === 'active' ? 'ghost' : 'green')}
                              disabled={busyId === account.account_id}
                              onClick={() => void toggleAccountStatus(account)}
                            >
                              {account.status === 'active' ? <Ban size={12} /> : <CheckCircle2 size={12} />}
                              {account.status === 'active' ? '停用' : '启用'}
                            </button>
                            <button
                              className="adm-btn sm ghost"
                              disabled={busyId === account.account_id}
                              onClick={() => void resetPassword(account)}
                            >
                              <KeyRound size={12} /> 重置密码
                            </button>
                          </div>
                        </td>
                      </tr>
                    ))}
                    {!filteredAccounts.length && (
                      <tr>
                        <td colSpan={6}>
                          <div className="adm-empty">{loading ? '正在加载账号…' : '没有匹配的账号'}</div>
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </section>
          )}

          {section === 'knowledge' && <KnowledgeSection knowledge={knowledge} loading={loading} />}

          {section === 'knowledge' && (
            <>
              <form className="adm-course-form adm-inline-course-form" onSubmit={createCourse}>
                <div className="adm-form-head">
                  <div className="adm-form-icon">
                    <BookOpen size={16} />
                  </div>
                  <div>
                    <h3>官方课程目录（内容兜底维护）</h3>
                    <p>教师自助开课入口开放前，由运维在这里兜底维护公共课程目录；学生自己的课程在「我的课程库」。</p>
                  </div>
                </div>
                <div className="adm-course-fields">
                  <label className="adm-field">
                    <span>课程代码</span>
                    <input
                      value={courseForm.code}
                      onChange={(event) => setCourseForm({ ...courseForm, code: event.target.value })}
                      placeholder="如 CS304"
                      maxLength={32}
                    />
                  </label>
                  <label className="adm-field">
                    <span>课程名称</span>
                    <input
                      value={courseForm.name}
                      onChange={(event) => setCourseForm({ ...courseForm, name: event.target.value })}
                      placeholder="如 数据库原理"
                      maxLength={120}
                    />
                  </label>
                  <label className="adm-field">
                    <span>学期</span>
                    <input
                      value={courseForm.term}
                      onChange={(event) => setCourseForm({ ...courseForm, term: event.target.value })}
                      placeholder="如 2026 秋"
                      maxLength={40}
                    />
                  </label>
                  <label className="adm-field">
                    <span>可见性</span>
                    <select
                      value={courseForm.visibility}
                      onChange={(event) => setCourseForm({ ...courseForm, visibility: event.target.value })}
                    >
                      <option value="enrolled">仅选课可见</option>
                      <option value="public">公开</option>
                    </select>
                  </label>
                  <button className="adm-btn solid" type="submit" disabled={creatingCourse}>
                    {creatingCourse ? <Loader2 size={14} className="spin" /> : <Plus size={14} />}
                    创建课程
                  </button>
                </div>
              </form>

              <section className="adm-panel">
                <div className="adm-panel-head">
                  <div className="adm-panel-title">
                    <h2>官方课程与知识库</h2>
                    <span className="adm-pill-count">{knowledge?.courses.length ?? 0}</span>
                    <small>只读视角：资料与切片覆盖情况</small>
                  </div>
                </div>
                <div className="adm-table-wrap">
                  <table className="adm-table">
                    <thead>
                      <tr>
                        <th>课程</th>
                        <th>学期</th>
                        <th>可见性</th>
                        <th>成员</th>
                        <th>资料（已发布 / 全部）</th>
                        <th>发布切片</th>
                        <th className="align-right">操作</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(knowledge?.courses || []).map((course) => (
                        <tr key={course.id}>
                          <td>
                            <div className="adm-account-cell">
                              <span className="adm-avatar role-course">{course.name.slice(0, 1)}</span>
                              <div>
                                <strong>{course.name}</strong>
                                <small>{course.code}</small>
                              </div>
                            </div>
                          </td>
                          <td className="adm-muted">{course.term}</td>
                          <td>
                            <span className={'adm-visibility ' + (course.visibility === 'public' ? 'public' : 'enrolled')}>
                              {course.visibility === 'public' ? '公开' : '仅选课'}
                            </span>
                          </td>
                          <td className="adm-muted">
                            <div className="adm-data-chips">
                              <span>{course.teachers} 教师</span>
                              <span>{course.students} 学生</span>
                            </div>
                          </td>
                          <td className="adm-muted">
                            <span className={course.published_documents ? 'adm-num-ok' : 'adm-num-warn'}>
                              {course.published_documents}
                            </span>{' '}
                            / {course.documents}
                          </td>
                          <td className="adm-muted">{course.chunks}</td>
                          <td>
                            <div className="adm-row-actions">
                              <button
                                className="adm-btn sm ghost"
                                disabled={busyId === `course-${course.id}`}
                                onClick={() => void toggleCourseVisibility(course)}
                              >
                                {course.visibility === 'public' ? '设为仅选课' : '设为公开'}
                              </button>
                            </div>
                          </td>
                        </tr>
                      ))}
                      {!knowledge?.courses.length && (
                        <tr>
                          <td colSpan={7}>
                            <div className="adm-empty">
                              {loading ? '正在加载知识库…' : '还没有官方课程，可在上方创建第一门课'}
                            </div>
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </section>

              <section className="adm-panel">
                <div className="adm-panel-head">
                  <div className="adm-panel-title">
                    <h2>用户自定义课程</h2>
                    <span className="adm-pill-count">{knowledge?.custom_course_total ?? 0}</span>
                    <small>学生 / 教师自助创建，参与各自 Agent 的检索</small>
                  </div>
                </div>
                <div className="adm-table-wrap">
                  <table className="adm-table">
                    <thead>
                      <tr>
                        <th>课程</th>
                        <th>归属账号</th>
                        <th>切片数</th>
                        <th>最近更新</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(knowledge?.custom_courses || []).map((course) => (
                        <tr key={course.id}>
                          <td>
                            <strong>{course.name}</strong>
                          </td>
                          <td className="adm-muted">
                            {course.owner_name}
                            <span className="adm-subtext">{course.owner_id}</span>
                          </td>
                          <td className="adm-muted">{course.chunks}</td>
                          <td className="adm-muted adm-nowrap">{formatTime(course.updated_at)}</td>
                        </tr>
                      ))}
                      {!knowledge?.custom_courses?.length && (
                        <tr>
                          <td colSpan={4}>
                            <div className="adm-empty">{loading ? '正在加载…' : '还没有用户创建自定义课程'}</div>
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}

          {section === 'models' && (
            <>
              <div className="adm-stats adm-stats-3">
                {(['chat', 'embedding', 'rerank'] as const).map((kind) => {
                  const stats = models?.by_kind?.[kind] || { providers: 0, accounts: 0 };
                  return (
                    <motion.div
                      key={kind}
                      className={'adm-stat tone-' + (kind === 'chat' ? 'green' : kind === 'embedding' ? 'blue' : 'violet')}
                      initial={{ opacity: 0, y: 12 }}
                      animate={{ opacity: 1, y: 0 }}
                      transition={{ duration: 0.3 }}
                    >
                      <div className="adm-stat-head">
                        <span className="adm-stat-icon">
                          {kind === 'chat' ? <MessageSquare size={18} /> : kind === 'embedding' ? <Cpu size={18} /> : <SlidersHorizontal size={18} />}
                        </span>
                        <span className="adm-stat-label">{KIND_LABELS[kind]}</span>
                      </div>
                      <div className="adm-stat-value">
                        {stats.providers}
                        <small>个服务</small>
                      </div>
                      <div className="adm-stat-sub">来自 {stats.accounts} 个账号的自助配置</div>
                    </motion.div>
                  );
                })}
              </div>

              <section className="adm-panel">
                <div className="adm-panel-head">
                  <div className="adm-panel-title">
                    <h2>平台默认检索模型</h2>
                    <small>运维统一接入的免费向量 / 重排模型：学生无需配置即可用 RAG；用户自己配置了同类型服务时优先用个人配置</small>
                  </div>
                </div>
                <div className="adm-platform-grid">
                  {(['embedding', 'rerank'] as const).map((kind) => {
                    const config = platform?.providers?.[kind];
                    const draft = platformDrafts[kind];
                    const preset = platform?.presets?.[kind];
                    const title = kind === 'embedding' ? '平台默认向量模型' : '平台默认重排模型';
                    return (
                      <div key={kind} className="adm-platform-card">
                        <div className="adm-platform-head">
                          <div>
                            <strong>{title}</strong>
                            <span>{config ? (config.enabled ? '已配置并启用' : '已保存，未启用') : '尚未配置'}</span>
                          </div>
                          <span className={'adm-status ' + (config?.enabled ? 'on' : 'off')}>
                            <i /> {config?.enabled ? '生效中' : '未生效'}
                          </span>
                        </div>
                        {preset && <p className="adm-platform-note">{preset.note}</p>}
                        <div className="adm-platform-fields">
                          <label className="adm-field">
                            <span>服务名称</span>
                            <input
                              value={draft.name}
                              onChange={(event) => updatePlatformDraft(kind, { name: event.target.value })}
                              placeholder={preset?.name}
                            />
                          </label>
                          <label className="adm-field">
                            <span>模型名</span>
                            <input
                              value={draft.model}
                              onChange={(event) => updatePlatformDraft(kind, { model: event.target.value })}
                              placeholder={preset?.model}
                            />
                          </label>
                          <label className="adm-field span-2">
                            <span>接口地址（Base URL）</span>
                            <input
                              value={draft.base_url}
                              onChange={(event) => updatePlatformDraft(kind, { base_url: event.target.value })}
                              placeholder={preset?.base_url}
                            />
                          </label>
                          <label className="adm-field span-2">
                            <span>
                              API Key
                              {config?.has_api_key ? `（已保存 ${config.api_key_hint}，留空保持不变）` : '（免费模型也需填平台申请的 Key）'}
                            </span>
                            <input
                              type="password"
                              autoComplete="off"
                              value={draft.api_key}
                              onChange={(event) => updatePlatformDraft(kind, { api_key: event.target.value })}
                              placeholder="sk-..."
                            />
                          </label>
                        </div>
                        <div className="adm-platform-foot">
                          <label className="check-row">
                            <input
                              type="checkbox"
                              checked={draft.enabled}
                              onChange={(event) => updatePlatformDraft(kind, { enabled: event.target.checked })}
                            />
                            <span>启用平台默认</span>
                          </label>
                          <div className="adm-row-actions">
                            {config && (
                              <button
                                className="adm-btn sm ghost"
                                disabled={platformBusy === 'test-' + kind}
                                onClick={() => void testPlatform(kind)}
                              >
                                {platformBusy === 'test-' + kind ? <Loader2 size={12} className="spin" /> : null}
                                测试连接
                              </button>
                            )}
                            <button
                              className="adm-btn sm solid"
                              disabled={platformBusy === 'save-' + kind}
                              onClick={() => void savePlatform(kind)}
                            >
                              {platformBusy === 'save-' + kind ? <Loader2 size={12} className="spin" /> : null}
                              保存
                            </button>
                            {config && (
                              <button
                                className="adm-btn sm ghost"
                                disabled={platformBusy === 'remove-' + kind}
                                onClick={() => void removePlatform(kind)}
                              >
                                移除
                              </button>
                            )}
                          </div>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </section>

              <section className="adm-panel">
                <div className="adm-panel-head">
                  <div className="adm-panel-title">
                    <h2>已接入的模型服务</h2>
                    <span className="adm-pill-count">{models?.providers.length ?? 0}</span>
                    <small>接口地址与密钥已脱敏处理；API Key 加密保存在库中，后台不可见</small>
                  </div>
                </div>
                <div className="adm-table-wrap">
                  <table className="adm-table">
                    <thead>
                      <tr>
                        <th>归属账号</th>
                        <th>服务名称</th>
                        <th>类型</th>
                        <th>模型</th>
                        <th>接口地址（脱敏）</th>
                        <th>状态</th>
                      </tr>
                    </thead>
                    <tbody>
                      {(models?.providers || []).map((provider) => (
                        <tr key={provider.id}>
                          <td>
                            <div className="adm-account-cell">
                              <span className="adm-avatar">{provider.owner_name.slice(0, 1).toUpperCase()}</span>
                              <div>
                                <strong>{provider.owner_name}</strong>
                                <small>{provider.owner_id}</small>
                              </div>
                            </div>
                          </td>
                          <td>
                            <strong>{provider.name}</strong>
                            <span className="adm-subtext">{provider.provider_type}</span>
                          </td>
                          <td>
                            <span className={'adm-kind-chip kind-' + provider.kind}>
                              {KIND_LABELS[provider.kind] || provider.kind}
                            </span>
                          </td>
                          <td className="adm-muted">{provider.model}</td>
                          <td className="adm-muted adm-url-cell">{provider.base_url || '—'}</td>
                          <td>
                            {provider.is_default ? (
                              <span className="adm-status on">
                                <i /> 默认
                              </span>
                            ) : (
                              <span className="adm-muted">备用</span>
                            )}
                          </td>
                        </tr>
                      ))}
                      {!models?.providers.length && (
                        <tr>
                          <td colSpan={6}>
                            <div className="adm-empty">
                              {loading ? '正在加载模型服务…' : '还没有用户配置模型服务'}
                            </div>
                          </td>
                        </tr>
                      )}
                    </tbody>
                  </table>
                </div>
              </section>
            </>
          )}

          {section === 'system' && (
            <section className="adm-panel">
              <div className="adm-panel-head">
                <div className="adm-panel-title">
                  <h2>运行环境</h2>
                  <small>只读快照，便于排障与部署核对</small>
                </div>
              </div>
              {systemInfo ? (
                <div className="adm-sys-grid">
                  <div className="adm-sys-card">
                    <div className="adm-sys-head">
                      <Server size={15} /> 应用环境
                    </div>
                    <dl>
                      <div>
                        <dt>运行模式</dt>
                        <dd>{systemInfo.env || '—'}</dd>
                      </div>
                      <div>
                        <dt>Schema 版本</dt>
                        <dd>
                          {Object.entries(systemInfo.db.schema_versions)
                            .map(([component, version]) => `${component} v${version}`)
                            .join(' · ') || '—'}
                        </dd>
                      </div>
                    </dl>
                  </div>

                  <div className="adm-sys-card">
                    <div className="adm-sys-head">
                      <HardDrive size={15} /> 业务数据库（SQLite）
                    </div>
                    <dl>
                      <div>
                        <dt>文件大小</dt>
                        <dd>{formatBytes(systemInfo.db.size_bytes)}</dd>
                      </div>
                      <div>
                        <dt>日志模式</dt>
                        <dd>{systemInfo.db.journal_mode || '—'}</dd>
                      </div>
                    </dl>
                  </div>

                  <div className="adm-sys-card">
                    <div className="adm-sys-head">
                      <Database size={15} /> 向量库（Qdrant）
                    </div>
                    <dl>
                      <div>
                        <dt>接入方式</dt>
                        <dd>{systemInfo.vector_store.mode === 'remote' ? '远程 Qdrant 服务' : '本地嵌入式存储'}</dd>
                      </div>
                      <div>
                        <dt>位置</dt>
                        <dd className="adm-break">{systemInfo.vector_store.location || '—'}</dd>
                      </div>
                    </dl>
                  </div>

                  <div className="adm-sys-card">
                    <div className="adm-sys-head">
                      <SlidersHorizontal size={15} /> 检索参数
                    </div>
                    <dl>
                      <div>
                        <dt>召回 / 重排</dt>
                        <dd>
                          候选 {systemInfo.retrieval.candidates ?? '—'} → Top {systemInfo.retrieval.top_k ?? '—'}
                        </dd>
                      </div>
                      <div>
                        <dt>重排开关</dt>
                        <dd>{systemInfo.retrieval.rerank_enabled ? '启用' : '关闭'}</dd>
                      </div>
                      <div>
                        <dt>模型超时</dt>
                        <dd>{systemInfo.retrieval.model_timeout_seconds ?? '—'} 秒</dd>
                      </div>
                    </dl>
                  </div>
                </div>
              ) : (
                <div className="adm-empty">{loading ? '正在读取系统状态…' : '暂无系统状态'}</div>
              )}
              <div className="adm-guide-note">
                <ShieldCheck size={14} />
                <span>
                  运维提示：本地嵌入式 Qdrant 同一时间只允许一个进程访问；备份可执行
                  <code> python run.py backup</code>。正式上线请设置生产环境、HTTPS 与随机 SECRET_KEY。
                </span>
              </div>
            </section>
          )}

          {section === 'audit' && (
            <section className="adm-panel">
              <div className="adm-panel-head">
                <div className="adm-panel-title">
                  <h2>操作记录</h2>
                  <span className="adm-pill-count">{events.length}</span>
                </div>
                <form className="adm-audit-search" onSubmit={searchAudit}>
                  <label className="adm-search">
                    <Search size={15} />
                    <input
                      value={auditQuery}
                      onChange={(event) => setAuditQuery(event.target.value)}
                      placeholder="按操作人、动作或对象搜索"
                    />
                  </label>
                  <button className="adm-btn sm ghost" type="submit" disabled={loading}>
                    {loading ? <Loader2 size={13} className="spin" /> : <Search size={13} />}
                    搜索
                  </button>
                </form>
              </div>

              <div className="adm-table-wrap">
                <table className="adm-table adm-audit-table">
                  <thead>
                    <tr>
                      <th>时间</th>
                      <th>操作人</th>
                      <th>动作</th>
                      <th>对象</th>
                      <th>详情</th>
                      <th>IP</th>
                    </tr>
                  </thead>
                  <tbody>
                    {events.map((event) => (
                      <tr key={event.id}>
                        <td className="adm-muted adm-nowrap">{formatTime(event.created_at)}</td>
                        <td>
                          <div className="adm-actor-cell">
                            <strong>{event.actor_id}</strong>
                            <small>{ROLE_LABELS[event.actor_role] || event.actor_role}</small>
                          </div>
                        </td>
                        <td>
                          <span className={'adm-action-chip tone-' + actionTone(event.action)}>
                            {actionLabel(event.action)}
                          </span>
                          <div className="adm-subtext">{event.action}</div>
                        </td>
                        <td>
                          <div className="adm-target-cell">
                            <strong>{event.target_type}</strong>
                            <small>#{event.target_id}</small>
                          </div>
                        </td>
                        <td className="adm-muted adm-detail-cell">{detailsSummary(event) || '—'}</td>
                        <td className="adm-muted adm-nowrap">{event.ip || '—'}</td>
                      </tr>
                    ))}
                    {!events.length && (
                      <tr>
                        <td colSpan={6}>
                          <div className="adm-empty">{loading ? '正在加载审计记录…' : '没有匹配的审计记录'}</div>
                        </td>
                      </tr>
                    )}
                  </tbody>
                </table>
              </div>
            </section>
          )}
        </div>
      </main>

      <AnimatePresence>
        {toast && (
          <motion.div
            className={'toast' + (toast.error ? ' error' : '')}
            initial={{ opacity: 0, y: 16, scale: 0.96 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={{ opacity: 0, y: 10, scale: 0.96 }}
          >
            {toast.error ? <AlertCircle size={16} /> : <Check size={16} />}
            <span>{toast.message}</span>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}

function KnowledgeSection({
  knowledge,
  loading,
}: {
  knowledge: KnowledgeSnapshot | null;
  loading: boolean;
}) {
  if (!knowledge) {
    return (
      <section className="adm-panel">
        <div className="adm-empty">{loading ? '正在读取知识库快照…' : '暂无知识库数据'}</div>
      </section>
    );
  }
  const publishedChunks = knowledge.published_chunks || 0;
  const embedded = knowledge.embedded_document_chunks || 0;
  const coverage = publishedChunks ? Math.min(100, Math.round((embedded / publishedChunks) * 100)) : 0;
  const statusOrder = ['published', 'pending_review', 'uploaded', 'processing', 'rejected', 'offline', 'process_failed'];

  return (
    <>
      <div className="adm-stats adm-stats-4">
        <motion.div className="adm-stat tone-green" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.3 }}>
          <div className="adm-stat-head">
            <span className="adm-stat-icon">
              <BookOpen size={18} />
            </span>
            <span className="adm-stat-label">已发布切片</span>
          </div>
          <div className="adm-stat-value">
            {knowledge.published_chunks}
            <small>/ 全部 {knowledge.chunks_total}</small>
          </div>
          <div className="adm-stat-sub">来自已发布课程资料的检索切片</div>
        </motion.div>

        <motion.div className="adm-stat tone-blue" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.05, duration: 0.3 }}>
          <div className="adm-stat-head">
            <span className="adm-stat-icon">
              <Cpu size={18} />
            </span>
            <span className="adm-stat-label">文档向量覆盖</span>
          </div>
          <div className="adm-stat-value">
            {coverage}
            <small>%</small>
          </div>
          <div className="adm-stat-sub">
            已向量化 {embedded} / 已发布切片 {publishedChunks}（首次检索时自动补齐）
          </div>
        </motion.div>

        <motion.div className="adm-stat tone-violet" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.1, duration: 0.3 }}>
          <div className="adm-stat-head">
            <span className="adm-stat-icon">
              <Bot size={18} />
            </span>
            <span className="adm-stat-label">自定义课程</span>
          </div>
          <div className="adm-stat-value">
            {knowledge.custom_course_total}
            <small>门</small>
          </div>
          <div className="adm-stat-sub">切片 {knowledge.custom_chunks} · 已向量化 {knowledge.embedded_custom_chunks}</div>
        </motion.div>

        <motion.div className="adm-stat tone-clay" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.15, duration: 0.3 }}>
          <div className="adm-stat-head">
            <span className="adm-stat-icon">
              <MessageSquare size={18} />
            </span>
            <span className="adm-stat-label">个人笔记资料</span>
          </div>
          <div className="adm-stat-value">
            {knowledge.note_chunks}
            <small>切片</small>
          </div>
          <div className="adm-stat-sub">已向量化 {knowledge.embedded_note_chunks}（随工作区 Agent 检索）</div>
        </motion.div>
      </div>

      <section className="adm-panel">
        <div className="adm-panel-head">
          <div className="adm-panel-title">
            <h2>资料状态分布</h2>
            <small>官方课程资料按发布状态统计</small>
          </div>
        </div>
        <div className="adm-status-row">
          {statusOrder.map((status) => (
            <span key={status} className={'adm-doc-status status-' + status}>
              {DOC_STATUS_LABELS[status] || status}
              <strong>{knowledge.documents_by_status[status] || 0}</strong>
            </span>
          ))}
        </div>
      </section>
    </>
  );
}

function OverviewSection({
  overview,
  loading,
  onGo,
}: {
  overview: Overview | null;
  loading: boolean;
  onGo: (section: Section) => void;
}) {
  if (!overview?.counts) {
    return (
      <section className="adm-panel">
        <div className="adm-empty">{loading ? '正在加载平台概览…' : '暂无数据'}</div>
      </section>
    );
  }
  const counts = overview.counts;

  const cards = [
    {
      label: '注册账号',
      value: String(counts.accounts),
      sub: `学生 ${counts.students} · 教师 ${counts.teachers} · 管理员 ${counts.admins}`,
      icon: <Users size={18} />,
      tone: 'green',
    },
    {
      label: '账号状态',
      value: `${counts.active_accounts}`,
      unit: '正常',
      sub: counts.disabled_accounts ? `已停用 ${counts.disabled_accounts} 个` : '没有停用账号',
      icon: <ShieldCheck size={18} />,
      tone: counts.disabled_accounts ? 'amber' : 'teal',
    },
    {
      label: '官方课程',
      value: String(counts.courses),
      sub: `资料 ${counts.published_documents} / ${counts.documents} 已发布`,
      icon: <BookOpen size={18} />,
      tone: 'clay',
    },
    {
      label: '学习 Agent',
      value: String(counts.workspaces),
      sub: `自定义课程 ${counts.custom_courses} · 课表条目 ${counts.timetable_entries}`,
      icon: <Bot size={18} />,
      tone: 'violet',
    },
    {
      label: '对话与消息',
      value: String(counts.messages),
      sub: `${counts.conversations} 个会话`,
      icon: <MessageSquare size={18} />,
      tone: 'blue',
    },
    {
      label: '模型服务',
      value: String(counts.model_providers),
      sub: `审计事件累计 ${counts.audit_events} 条`,
      icon: <Cpu size={18} />,
      tone: 'sage',
    },
  ];

  return (
    <>
      <div className="adm-stats">
        {cards.map((card, index) => (
          <motion.div
            key={card.label}
            className={'adm-stat tone-' + card.tone}
            initial={{ opacity: 0, y: 14 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: index * 0.045, duration: 0.32, ease: [0.22, 1, 0.36, 1] }}
          >
            <div className="adm-stat-head">
              <span className="adm-stat-icon">{card.icon}</span>
              <span className="adm-stat-label">{card.label}</span>
            </div>
            <div className="adm-stat-value">
              {card.value}
              {card.unit && <small>{card.unit}</small>}
            </div>
            <div className="adm-stat-sub">{card.sub}</div>
          </motion.div>
        ))}
      </div>

      <div className="adm-overview-grid">
        <section className="adm-panel">
          <div className="adm-panel-head">
            <div className="adm-panel-title">
              <h2>最近操作</h2>
              <small>更新于 {formatTime(overview.generated_at)}</small>
            </div>
            <button className="adm-link-btn" onClick={() => onGo('audit')}>
              全部审计 <ArrowUpRight size={13} />
            </button>
          </div>
          <ul className="adm-timeline">
            {overview.recent_audit.map((event) => (
              <li key={event.id}>
                <span className={'adm-timeline-dot tone-' + actionTone(event.action)} />
                <div className="adm-timeline-body">
                  <strong>{actionLabel(event.action)}</strong>
                  <span>
                    {event.actor_id}（{ROLE_LABELS[event.actor_role] || event.actor_role}）→ {event.target_type} #
                    {event.target_id}
                  </span>
                </div>
                <time>{formatTime(event.created_at)}</time>
              </li>
            ))}
            {!overview.recent_audit.length && <li className="adm-empty">暂无操作记录</li>}
          </ul>
        </section>

        <section className="adm-panel adm-guide">
          <div className="adm-panel-head">
            <div className="adm-panel-title">
              <h2>运维入口</h2>
            </div>
          </div>
          <div className="adm-guide-list">
            <button className="adm-guide-item" onClick={() => onGo('accounts')}>
              <span className="adm-guide-icon green">
                <Users size={16} />
              </span>
              <span className="adm-guide-text">
                <strong>账号管理</strong>
                <small>停用违规账号、重置忘记的密码</small>
              </span>
              <ArrowUpRight size={14} />
            </button>
            <button className="adm-guide-item" onClick={() => onGo('knowledge')}>
              <span className="adm-guide-icon clay">
                <BookOpen size={16} />
              </span>
              <span className="adm-guide-text">
                <strong>知识库运维</strong>
                <small>看资料状态、切片与向量覆盖率</small>
              </span>
              <ArrowUpRight size={14} />
            </button>
            <button className="adm-guide-item" onClick={() => onGo('system')}>
              <span className="adm-guide-icon violet">
                <Server size={16} />
              </span>
              <span className="adm-guide-text">
                <strong>系统状态</strong>
                <small>数据库、Qdrant 与检索参数快照</small>
              </span>
              <ArrowUpRight size={14} />
            </button>
          </div>
          <div className="adm-guide-note">
            <ShieldCheck size={14} />
            <span>这里没有“课程审批”“学生名单”这类教务功能——学习、选课、问答都由用户在学习端自助完成。</span>
          </div>
        </section>
      </div>
    </>
  );
}
