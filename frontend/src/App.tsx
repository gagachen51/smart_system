import { FormEvent, useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  AlertCircle,
  ArrowUp,
  Bell,
  BookOpen,
  Bot,
  CalendarClock,
  Check,
  ChevronDown,
  ClipboardList,
  Compass,
  Copy,
  Download,
  Edit3,
  FileText,
  Film,
  Flag,
  FolderKanban,
  FolderOpen,
  GraduationCap,
  Library,
  ListChecks,
  Loader2,
  LogOut,
  Menu,
  MessageSquare,
  Music2,
  Paperclip,
  Plus,
  Presentation,
  Search,
  Settings,
  Sparkles,
  Square,
  Table2,
  Trash2,
  UploadCloud,
  UserRound,
  X,
} from 'lucide-react';
import { api, ApiError, apiUpload, setCsrf, setUnauthorizedHandler, streamChat } from './api';
import AssignmentsModal from './AssignmentsModal';
import CourseLibraryModal from './CourseLibraryModal';
import CourseMaterialsModal from './CourseMaterialsModal';
import AdminConsole from './AdminConsole';
import GapModal from './GapModal';
import QuizModal from './QuizModal';
import Markdown from './Markdown';
import OnboardingTour, { type TourStep } from './OnboardingTour';
import SettingsModal from './SettingsModal';
import TeachingModal from './TeachingModal';
import TimetableModal from './TimetableModal';
import WorkspaceModal from './WorkspaceModal';
import type { AgentStatus, Attachment, ChatMessage, Conversation, MessageAttachmentRef, NotificationItem, OnboardingState, User, Workspace } from './types';

const MODE_LABEL: Record<string, string> = {
  rag: '课程知识库',
  assignment: 'AI 作业',
  lecture: 'PPT 讲稿',
  timetable: '课表查询',
  refused: '资料不足',
  setup_required: '需要配置',
  error: '生成异常',
  extractive: '检索摘录',
};

const ATTACHMENT_ACCEPT =
  '.pdf,.docx,.pptx,.xlsx,.xlsm,.csv,.tsv,.txt,.md,.markdown,.json,.log,.xml,.yaml,.yml,.html,.htm,.mp3,.wav,.m4a,.ogg,.flac,.aac,.mp4,.m4v,.mov,.webm,.mkv';
const MAX_UPLOAD_BYTES = 50 * 1024 * 1024;

function attachmentIcon(kind: string) {
  if (kind === 'audio') return <Music2 size={13} />;
  if (kind === 'video') return <Film size={13} />;
  if (kind === 'xlsx' || kind === 'csv') return <Table2 size={13} />;
  if (kind === 'pptx') return <Presentation size={13} />;
  return <FileText size={13} />;
}

function formatBytes(size: number): string {
  if (!size && size !== 0) return '';
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(0)} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

function attachmentSummary(attachment: Pick<Attachment, 'kind' | 'chunk_count'>): string {
  const kindLabel =
    { audio: '音频转写', video: '视频转写', pdf: 'PDF', docx: 'Word', pptx: 'PPT', xlsx: 'Excel', csv: 'CSV', text: '文本' }[
      attachment.kind
    ] || attachment.kind;
  return `${kindLabel} · ${attachment.chunk_count || 1} 段`;
}

function messageAttachmentRefs(message: ChatMessage): MessageAttachmentRef[] {
  if (message.attachments && message.attachments.length > 0) return message.attachments;
  const fromMeta = message.meta?.attachments;
  if (Array.isArray(fromMeta)) {
    return fromMeta.filter((item): item is MessageAttachmentRef => !!item && typeof item === 'object' && 'filename' in item);
  }
  return [];
}

function Toast({ toast }: { toast: { message: string; error?: boolean } | null }) {
  return (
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
  );
}

export default function App() {
  const [authState, setAuthState] = useState<'loading' | 'login' | 'change' | 'app'>('loading');
  const [authMode, setAuthMode] = useState<'login' | 'register'>('login');
  const [prefillAccount, setPrefillAccount] = useState('');
  const [registerRole, setRegisterRole] = useState<'student' | 'teacher'>('student');
  const [user, setUser] = useState<User | null>(null);
  const [notice, setNotice] = useState('');
  const [toast, setToast] = useState<{ message: string; error?: boolean } | null>(null);
  const toastTimer = useRef<number | null>(null);

  const showToast = useCallback((message: string, error = false) => {
    setToast({ message, error });
    if (toastTimer.current) window.clearTimeout(toastTimer.current);
    toastTimer.current = window.setTimeout(() => setToast(null), 3200);
  }, []);

  useEffect(() => {
    setUnauthorizedHandler(() => {
      setUser(null);
      setCsrf(null);
      setAuthState('login');
      setNotice('登录状态已失效，请重新登录。');
    });
    api<{ user: User; csrf_token: string }>('/auth/me')
      .then((data) => {
        setCsrf(data.csrf_token);
        setUser(data.user);
        setAuthState(data.user.must_change_password ? 'change' : 'app');
      })
      .catch(() => {
        setNotice('');
        setAuthState('login');
      });
  }, []);

  const handleLogin = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const body = Object.fromEntries(new FormData(form));
    setNotice('');
    try {
      const data = await api<{ user: User; csrf_token: string }>('/auth/login', { method: 'POST', body });
      setCsrf(data.csrf_token);
      setUser(data.user);
      form.reset();
      setAuthState(data.user.must_change_password ? 'change' : 'app');
    } catch (err: any) {
      setNotice(err.status === 401 ? '账号或密码有误，请重试。' : err.message || '登录失败');
    }
  };

  const handleRegister = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const body = Object.fromEntries(new FormData(form)) as Record<string, string>;
    const account = (body.account || '').trim();
    const password = body.password || '';
    const confirm = body.confirm_password || '';
    const displayName = (body.display_name || '').trim();
    if (password !== confirm) {
      setNotice('两次输入的密码不一致，请重新输入。');
      return;
    }
    setNotice('');
    try {
      await api('/auth/register', {
        method: 'POST',
        body: { account, password, display_name: displayName, role: registerRole },
      });
      form.reset();
      setPrefillAccount(account);
      setAuthMode('login');
      setNotice('注册成功！请使用刚才的账号和密码登录。');
    } catch (err: any) {
      if (err.status === 409) {
        setNotice('该账号已被注册，请更换账号或直接登录。');
      } else if (err.code === 'WEAK_PASSWORD') {
        setNotice('密码至少 8 位，且需包含大写字母、小写字母、数字、符号中的三类。');
      } else {
        setNotice(err.message || '注册失败，请稍后重试');
      }
    }
  };

  const handleChangePassword = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const form = event.currentTarget;
    const body = Object.fromEntries(new FormData(form));
    setNotice('');
    try {
      await api('/auth/change-password', { method: 'POST', body });
      form.reset();
      setCsrf(null);
      setUser(null);
      setAuthState('login');
      setNotice('密码已更新，请使用新密码重新登录。');
    } catch (err: any) {
      const messages: Record<string, string> = {
        INVALID_PASSWORD: '当前密码不正确。',
        WEAK_PASSWORD: '新密码至少 8 位，且需包含大写字母、小写字母、数字、符号中的三类。',
      };
      setNotice(messages[err.code] || err.message || '修改密码失败');
    }
  };

  const logout = async () => {
    try {
      await api('/auth/logout', { method: 'POST' });
    } catch {
      // ignore
    }
    setCsrf(null);
    setUser(null);
    setAuthState('login');
    setAuthMode('login');
    setNotice('');
  };

  if (authState === 'loading') {
    return (
      <div className="auth-screen">
        <div className="auth-orb orb-one" />
        <div className="auth-orb orb-two" />
        <div className="loading-brand">
          <GraduationCap size={28} />
          <span>知课</span>
          <Loader2 size={18} className="spin" />
        </div>
      </div>
    );
  }

  if (authState === 'login' || authState === 'change') {
    return (
      <div className="auth-screen">
        <div className="auth-orb orb-one" />
        <div className="auth-orb orb-two" />
        <div className="auth-orb orb-three" />
        <motion.div className="auth-card" initial={{ opacity: 0, y: 24 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5 }}>
          <div className="auth-brand">
            <div className="brand-mark">
              <GraduationCap size={24} />
            </div>
            <div>
              <h1>知课</h1>
              <p>课程学习智能助手 · RAG 知识检索</p>
            </div>
          </div>
          {authState === 'login' && (
            <div className="auth-tabs">
              {(['login', 'register'] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  className={'auth-tab' + (authMode === mode ? ' active' : '')}
                  onClick={() => {
                    setAuthMode(mode);
                    setNotice('');
                  }}
                >
                  {authMode === mode && (
                    <motion.span
                      layoutId="authTabBg"
                      className="auth-tab-bg"
                      transition={{ type: 'spring', damping: 26, stiffness: 320 }}
                    />
                  )}
                  <span>{mode === 'login' ? '登录' : '注册'}</span>
                </button>
              ))}
            </div>
          )}
          {notice && <div className="auth-notice">{notice}</div>}
          {authState === 'login' ? (
            authMode === 'login' ? (
              <motion.form
                key="login-form"
                onSubmit={handleLogin}
                className="auth-form"
                initial={{ opacity: 0, x: -10 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ duration: 0.22 }}
              >
                <label className="field">
                  <span>账号</span>
                  <input
                    key={prefillAccount}
                    name="account"
                    autoComplete="username"
                    maxLength={64}
                    required
                    defaultValue={prefillAccount}
                    placeholder="请输入学号 / 账号"
                  />
                </label>
                <label className="field">
                  <span>密码</span>
                  <input name="password" type="password" autoComplete="current-password" maxLength={128} required placeholder="请输入密码" />
                </label>
                <button className="btn primary large full" type="submit">
                  登录并开始学习
                </button>
                <p className="auth-switch-tip">
                  还没有账号？
                  <button
                    type="button"
                    className="link-btn"
                    onClick={() => {
                      setAuthMode('register');
                      setNotice('');
                    }}
                  >
                    立即注册
                  </button>
                </p>
              </motion.form>
            ) : (
              <motion.form
                key="register-form"
                onSubmit={handleRegister}
                className="auth-form"
                initial={{ opacity: 0, x: 10 }}
                animate={{ opacity: 1, x: 0 }}
                transition={{ duration: 0.22 }}
              >
                <label className="field">
                  <span>账号</span>
                  <input
                    name="account"
                    autoComplete="username"
                    minLength={3}
                    maxLength={32}
                    required
                    placeholder="学号或用户名（3-32 位字母 / 数字 / _ . -）"
                  />
                </label>
                <label className="field">
                  <span>昵称</span>
                  <input name="display_name" autoComplete="nickname" maxLength={40} placeholder="展示给其他同学 / 老师的名字（可选）" />
                </label>
                <div className="field">
                  <span>身份</span>
                  <div className="role-toggle">
                    <button
                      type="button"
                      className={registerRole === 'student' ? 'active' : ''}
                      onClick={() => setRegisterRole('student')}
                    >
                      <GraduationCap size={15} /> 学生
                    </button>
                    <button
                      type="button"
                      className={registerRole === 'teacher' ? 'active' : ''}
                      onClick={() => setRegisterRole('teacher')}
                    >
                      <BookOpen size={15} /> 教师
                    </button>
                  </div>
                </div>
                <label className="field">
                  <span>密码</span>
                  <input
                    name="password"
                    type="password"
                    autoComplete="new-password"
                    minLength={8}
                    maxLength={128}
                    required
                    placeholder="至少 8 位，包含大写 / 小写 / 数字 / 符号中的三类"
                  />
                </label>
                <label className="field">
                  <span>确认密码</span>
                  <input
                    name="confirm_password"
                    type="password"
                    autoComplete="new-password"
                    minLength={8}
                    maxLength={128}
                    required
                    placeholder="再输入一次密码"
                  />
                </label>
                <button className="btn primary large full" type="submit">
                  注册账号
                </button>
                <p className="auth-switch-tip">
                  已有账号？
                  <button
                    type="button"
                    className="link-btn"
                    onClick={() => {
                      setAuthMode('login');
                      setNotice('');
                    }}
                  >
                    返回登录
                  </button>
                </p>
              </motion.form>
            )
          ) : (
            <form onSubmit={handleChangePassword} className="auth-form">
              <p className="auth-tip">首次登录需要修改初始密码后继续使用。</p>
              <label className="field">
                <span>当前密码</span>
                <input name="old_password" type="password" autoComplete="current-password" maxLength={128} required />
              </label>
              <label className="field">
                <span>新密码</span>
                <input name="new_password" type="password" autoComplete="new-password" minLength={8} maxLength={128} required placeholder="至少 8 位，包含三类字符" />
              </label>
              <button className="btn primary large full" type="submit">
                保存新密码
              </button>
            </form>
          )}
          <div className="auth-foot">
            <Sparkles size={14} />
            <span>课程 Agent · 图片课表识别 · 自定义课程库 · 混合检索与引用溯源</span>
          </div>
        </motion.div>
        <Toast toast={toast} />
      </div>
    );
  }

  if (user!.role === 'admin') {
    return <AdminConsole user={user!} onLogout={logout} showToast={showToast} toast={toast} />;
  }

  return <ChatApp user={user!} onLogout={logout} showToast={showToast} toast={toast} />;
}

function ChatApp({
  user,
  onLogout,
  showToast,
  toast,
}: {
  user: User;
  onLogout: () => void;
  showToast: (message: string, error?: boolean) => void;
  toast: { message: string; error?: boolean } | null;
}) {
  const [workspaces, setWorkspaces] = useState<Workspace[]>([]);
  const [activeWsId, setActiveWsId] = useState<number | null>(null);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeConvId, setActiveConvId] = useState<number | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [attachments, setAttachments] = useState<Attachment[]>([]);
  const [uploadingCount, setUploadingCount] = useState(0);
  const [dragOver, setDragOver] = useState(false);
  const [input, setInput] = useState('');
  const [sending, setSending] = useState(false);
  const [loadingMessages, setLoadingMessages] = useState(false);
  const [status, setStatus] = useState<AgentStatus | null>(null);
  const [search, setSearch] = useState('');
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [workspaceModalOpen, setWorkspaceModalOpen] = useState(false);
  const [agentModalNew, setAgentModalNew] = useState(false);
  const [courseLibraryOpen, setCourseLibraryOpen] = useState(false);
  const [timetableOpen, setTimetableOpen] = useState(false);
  const [teachingOpen, setTeachingOpen] = useState(false);
  const [quizOpen, setQuizOpen] = useState(false);
  const [gapOpen, setGapOpen] = useState(false);
  const [gapQuestion, setGapQuestion] = useState('');
  const [materialsOpen, setMaterialsOpen] = useState(false);
  const [assignmentsOpen, setAssignmentsOpen] = useState(false);
  const [assignmentInitialId, setAssignmentInitialId] = useState<number | null>(null);
  const [notifications, setNotifications] = useState<NotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [notifyOpen, setNotifyOpen] = useState(false);
  const [tourOpen, setTourOpen] = useState(false);
  const [tourTimetableTab, setTourTimetableTab] = useState<'table' | 'settings' | undefined>(undefined);
  const [onboarding, setOnboarding] = useState<OnboardingState | null>(null);
  const tourAutoRef = useRef(false);
  const [wsMenuOpen, setWsMenuOpen] = useState(false);
  const abortRef = useRef<AbortController | null>(null);
  const bottomRef = useRef<HTMLDivElement | null>(null);
  const textareaRef = useRef<HTMLTextAreaElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const activeConvRef = useRef<number | null>(null);

  useEffect(() => {
    activeConvRef.current = activeConvId;
  }, [activeConvId]);

  const activeWorkspace = useMemo(
    () => workspaces.find((w) => w.id === activeWsId) || null,
    [workspaces, activeWsId],
  );

  const activeConversation = useMemo(
    () => conversations.find((c) => c.id === activeConvId) || null,
    [conversations, activeConvId],
  );

  const activeConversations = useMemo(() => {
    const keyword = search.trim().toLowerCase();
    return conversations.filter(
      (conv) =>
        conv.workspace_id === activeWsId && (!keyword || conv.title.toLowerCase().includes(keyword)),
    );
  }, [conversations, activeWsId, search]);

  const refreshWorkspaces = useCallback(async () => {
    const data = await api<{ workspaces: Workspace[] }>('/workspaces');
    setWorkspaces(data.workspaces);
    return data.workspaces;
  }, []);

  const refreshConversations = useCallback(async () => {
    const data = await api<{ conversations: Conversation[] }>('/conversations');
    setConversations(data.conversations);
    return data.conversations;
  }, []);

  const refreshStatus = useCallback(async () => {
    try {
      const data = await api<AgentStatus>('/agent/status');
      setStatus(data);
    } catch {
      // ignore status refresh failure
    }
  }, []);

  const loadNotifications = useCallback(async () => {
    try {
      const data = await api<{ notifications: NotificationItem[]; unread: number }>('/notifications');
      setNotifications(data.notifications || []);
      setUnreadCount(data.unread || 0);
    } catch {
      // ignore notification refresh failure
    }
  }, []);

  useEffect(() => {
    void loadNotifications();
    const timer = window.setInterval(() => void loadNotifications(), 45000);
    return () => window.clearInterval(timer);
  }, [loadNotifications]);

  useEffect(() => {
    (async () => {
      try {
        const list = await refreshWorkspaces();
        const saved = Number(window.localStorage.getItem('smart_active_workspace') || 0);
        const initial = list.find((w) => w.id === saved) || list[0];
        if (initial) setActiveWsId(initial.id);
        await Promise.all([refreshConversations(), refreshStatus()]);
      } catch (err: any) {
        showToast(err.message || '初始化失败', true);
      }
    })();
  }, [refreshWorkspaces, refreshConversations, refreshStatus, showToast]);

  useEffect(() => {
    let timer: number | undefined;
    api<OnboardingState>('/onboarding')
      .then((data) => {
        setOnboarding(data);
        if (!data.completed && !tourAutoRef.current) {
          tourAutoRef.current = true;
          timer = window.setTimeout(() => setTourOpen(true), 700);
        }
      })
      .catch(() => undefined);
    return () => {
      if (timer) window.clearTimeout(timer);
    };
  }, []);

  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: sending ? 'auto' : 'smooth', block: 'end' });
  }, [messages, sending]);

  useEffect(() => {
    if (!textareaRef.current) return;
    textareaRef.current.style.height = 'auto';
    textareaRef.current.style.height = Math.min(textareaRef.current.scrollHeight, 160) + 'px';
  }, [input]);

  const selectWorkspace = (id: number) => {
    if (sending) {
      showToast('正在生成回答，请稍候再切换 Agent', true);
      return;
    }
    setActiveWsId(id);
    window.localStorage.setItem('smart_active_workspace', String(id));
    setActiveConvId(null);
    setMessages([]);
    setAttachments([]);
    setSidebarOpen(false);
    setWsMenuOpen(false);
  };

  const openConversation = async (conv: Conversation) => {
    if (sending) {
      showToast('正在生成回答，请稍候再切换会话', true);
      return;
    }
    setActiveConvId(conv.id);
    if (conv.workspace_id !== activeWsId) setActiveWsId(conv.workspace_id);
    setSidebarOpen(false);
    setLoadingMessages(true);
    setAttachments([]);
    try {
      const data = await api<{ messages: ChatMessage[]; attachments?: Attachment[] }>(
        `/conversations/${conv.id}/messages`,
      );
      setMessages(data.messages);
      setAttachments(data.attachments || []);
    } catch (err: any) {
      showToast(err.message || '加载会话失败', true);
    } finally {
      setLoadingMessages(false);
    }
  };

  const newChat = () => {
    if (sending) {
      showToast('正在生成回答，请稍候', true);
      return;
    }
    setActiveConvId(null);
    setMessages([]);
    setAttachments([]);
    setSidebarOpen(false);
  };

  const ensureConversation = async (): Promise<number | null> => {
    if (activeConvId) return activeConvId;
    if (!activeWsId) {
      showToast('请先新建或选择一个 Agent', true);
      return null;
    }
    const conv = await api<Conversation>('/conversations', {
      method: 'POST',
      body: { workspace_id: activeWsId },
    });
    activeConvRef.current = conv.id;
    setActiveConvId(conv.id);
    await refreshConversations().catch(() => undefined);
    return conv.id;
  };

  const uploadFiles = async (files: File[]) => {
    if (!files.length) return;
    const accepted: File[] = [];
    for (const file of files) {
      if (file.size > MAX_UPLOAD_BYTES) {
        showToast(`「${file.name}」超过 50MB 上限，未上传`, true);
      } else {
        accepted.push(file);
      }
    }
    if (!accepted.length) return;
    let convId = activeConvId;
    if (!convId) {
      try {
        convId = await ensureConversation();
      } catch (err: any) {
        showToast(err.message || '创建对话失败，请稍后重试', true);
        return;
      }
      if (!convId) return;
    }
    setUploadingCount((count) => count + accepted.length);
    for (const file of accepted) {
      try {
        const form = new FormData();
        form.append('file', file, file.name);
        const uploaded = await apiUpload<Attachment>(`/conversations/${convId}/attachments`, form);
        if (activeConvRef.current === convId) {
          setAttachments((prev) => [...prev, uploaded]);
        }
        const transcribeHint =
          uploaded.kind === 'audio' || uploaded.kind === 'video' ? '，已完成语音转写' : '';
        showToast(`「${uploaded.filename}」已解析${transcribeHint}，可以直接向它提问`);
      } catch (err: any) {
        showToast(err.message || `「${file.name}」上传失败`, true);
      } finally {
        setUploadingCount((count) => Math.max(0, count - 1));
      }
    }
  };

  const removeAttachment = async (attachmentId: number) => {
    if (!activeConvId) return;
    try {
      await api(`/conversations/${activeConvId}/attachments/${attachmentId}`, { method: 'DELETE' });
      setAttachments((prev) => prev.filter((item) => item.id !== attachmentId));
    } catch (err: any) {
      showToast(err.message || '删除附件失败，请稍后重试', true);
    }
  };

  const send = async (raw?: string) => {
    const typed = (raw ?? input).trim();
    const fallback = attachments.length > 0 ? '请总结这些附件的主要内容与关键知识点。' : '';
    const content = typed || fallback;
    if (!content || sending) return;
    if (!activeWsId) {
      showToast('请先新建或选择一个 Agent', true);
      return;
    }
    setInput('');
    setSending(true);
    const controller = new AbortController();
    abortRef.current = controller;
    const assistantId = 'stream-' + Date.now();
    let convId = activeConvId;
    let pushed = false;
    const sentAttachments: MessageAttachmentRef[] = attachments.map((item) => ({
      id: item.id,
      filename: item.filename,
      kind: item.kind,
    }));
    const sentAttachmentIds = sentAttachments.map((item) => item.id as number);
    try {
      if (!convId) {
        const conv = await api<Conversation>('/conversations', {
          method: 'POST',
          body: { workspace_id: activeWsId },
        });
        convId = conv.id;
        activeConvRef.current = conv.id;
        setActiveConvId(conv.id);
      }
      const userMessage: ChatMessage = {
        id: 'user-' + Date.now(),
        role: 'user',
        content,
        attachments: sentAttachments,
      };
      setMessages((prev) => [
        ...prev,
        userMessage,
        { id: assistantId, role: 'assistant', content: '', streaming: true, citations: [], mode: '' },
      ]);
      pushed = true;
      let full = '';
      await streamChat(
        convId,
        content,
        {
          onMeta: (meta) => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantId
                  ? { ...msg, mode: meta.mode, meta: meta.meta, citations: meta.citations || [] }
                  : msg,
              ),
            );
          },
          onDelta: (delta) => {
            full += delta;
            setMessages((prev) =>
              prev.map((msg) => (msg.id === assistantId ? { ...msg, content: full } : msg)),
            );
          },
          onDone: (done) => {
            setMessages((prev) =>
              prev.map((msg) =>
                msg.id === assistantId
                  ? {
                      ...msg,
                      id: done.message_id,
                      streaming: false,
                      mode: done.mode,
                      meta: done.meta,
                      citations: done.citations || [],
                      followups: done.followups || [],
                    }
                  : msg,
              ),
            );
          },
          onError: (message) => showToast(message, true),
        },
        controller.signal,
        sentAttachmentIds,
      );
      if (controller.signal.aborted) {
        setMessages((prev) =>
          prev.map((msg) => (msg.id === assistantId ? { ...msg, streaming: false } : msg)),
        );
      }
      await Promise.all([refreshConversations(), refreshStatus()]);
    } catch (err: any) {
      if (!(err instanceof ApiError && err.code === 'UNAUTHENTICATED')) {
        showToast(err.message || '发送失败，请稍后重试', true);
      }
      if (pushed) {
        setMessages((prev) =>
          prev.filter((msg) => !(msg.id === assistantId && !msg.content)),
        );
      }
    } finally {
      setSending(false);
      abortRef.current = null;
    }
  };

  const stop = () => {
    abortRef.current?.abort();
  };

  const renameConversation = async (conv: Conversation) => {
    const next = window.prompt('重命名会话', conv.title);
    if (!next || !next.trim()) return;
    try {
      await api(`/conversations/${conv.id}`, { method: 'PUT', body: { title: next.trim() } });
      await refreshConversations();
    } catch (err: any) {
      showToast(err.message || '重命名失败', true);
    }
  };

  const removeConversation = async (conv: Conversation) => {
    if (!window.confirm(`确定删除会话「${conv.title}」吗？`)) return;
    try {
      await api(`/conversations/${conv.id}`, { method: 'DELETE' });
      if (activeConvId === conv.id) {
        setActiveConvId(null);
        setMessages([]);
      }
      await refreshConversations();
      showToast('会话已删除');
    } catch (err: any) {
      showToast(err.message || '删除失败', true);
    }
  };

  const copyMessage = async (content: string) => {
    try {
      await navigator.clipboard.writeText(content);
      showToast('已复制回答');
    } catch {
      showToast('复制失败，请手动选择文本', true);
    }
  };

  const openAgentModal = (createNew: boolean) => {
    setAgentModalNew(createNew);
    setWorkspaceModalOpen(true);
  };

  const closeAllModals = () => {
    setSettingsOpen(false);
    setWorkspaceModalOpen(false);
    setCourseLibraryOpen(false);
    setTimetableOpen(false);
    setTeachingOpen(false);
    setQuizOpen(false);
    setGapOpen(false);
    setTourTimetableTab(undefined);
    setWsMenuOpen(false);
  };

  const finishTour = async (result: 'completed' | 'skipped') => {
    setTourOpen(false);
    try {
      const data = await api<OnboardingState>('/onboarding/complete', {
        method: 'POST',
        body: { action: result },
      });
      setOnboarding(data);
    } catch (err: any) {
      showToast(err.message || '保存导览状态失败', true);
    }
  };

  const tourSteps: TourStep[] = [
    {
      id: 'intro',
      title: '欢迎使用知课 · 1 分钟上手',
      description:
        '这是面向课程学习的智能 Agent 系统。\n接下来带你过一遍：课程 Agent、新对话与会话、课表导入、校历与作息、我的课程库、Agent 配置、模型服务和提问回答。\n可随时点「跳过教学」或「跳过此步」；之后也能在左侧栏「新手指引」重看。',
      placement: 'center',
      onEnter: () => closeAllModals(),
    },
    {
      id: 'agent',
      title: '当前 Agent：你的课程学习空间',
      description:
        '每个 Agent 组合若干门课程与资料（例如「数据库 + 数据结构」或「课内 + 课外」），对话只在它的范围内检索。\n点击这里可切换 Agent，或在下拉菜单里选择「新建 Agent」。',
      target: '[data-tour="agent-switcher"]',
      placement: 'right',
    },
    {
      id: 'new-chat',
      title: '新对话：随时开始一个新问题',
      description:
        '点击「新对话」会在当前 Agent 下开启空白会话；不同会话相互独立，历史会话会保存在下方列表中。',
      target: '[data-tour="new-chat"]',
      placement: 'right',
    },
    {
      id: 'sessions',
      title: '会话记录：搜索、重命名、删除',
      description:
        '这里按时间列出当前 Agent 的历史会话。\n· 上方搜索框可按标题筛选\n· 点击会话继续上次的多轮问答\n· 悬停会话右侧可重命名或删除',
      target: '[data-tour="conv-panel"]',
      placement: 'right',
    },
    {
      id: 'timetable-import',
      title: '我的课表：图片 / Excel / 文本智能导入',
      description:
        '支持拖拽课表图片（本地 OCR 识别，配置视觉模型后更准）、Excel（xlsx）、CSV/TXT，或直接粘贴文字/表格。\n系统先给出识别预览，可删除错误条目，确认后批量入库；也能在下方手动添加单节课。',
      target: '[data-tour="timetable-import"]',
      placement: 'right',
      onEnter: () => {
        closeAllModals();
        setTimetableOpen(true);
        setTourTimetableTab('table');
      },
      onLeave: () => {
        setTimetableOpen(false);
        setTourTimetableTab(undefined);
      },
    },
    {
      id: 'timetable-settings',
      title: '校历与作息：第几周、几点上课由这里决定',
      description:
        '切到「校历与作息」标签页：\n· 校历：第一周开始日期、学期总周数、周次校准，用于计算当前第几周和过滤单双周/起止周\n· 作息：每天节数、第一节课时间、每节课分钟数、课间休息、午休位置与时长\n保存后自动生成每节上下课时间并实时预览；无论课表来自图片、Excel 还是手动录入，都在这里配置。',
      target: '[data-tour="calendar-settings"]',
      placement: 'center',
      onEnter: () => {
        setTimetableOpen(true);
        setTourTimetableTab('settings');
      },
      onLeave: () => {
        setTimetableOpen(false);
        setTourTimetableTab(undefined);
      },
    },
    {
      id: 'library',
      title: '我的课程库：官方课程 + 你的自定义课程',
      description:
        '集中管理课程：\n· 左上：官方课程（由教师/管理员发布）\n· 右侧「我的自定义课程」：新建/编辑课外课程或自学内容，粘贴大纲/笔记后自动切片并参与检索\n· 课表识别出的课程可一键加入课程库\n建好后在 Agent 配置里勾选，它就进入该 Agent 的知识范围。',
      target: '[data-tour="course-library"]',
      placement: 'center',
      onEnter: () => {
        closeAllModals();
        setCourseLibraryOpen(true);
      },
      onLeave: () => setCourseLibraryOpen(false),
    },
    {
      id: 'agent-config',
      title: 'Agent 配置：决定这个 Agent 学什么',
      description:
        '在这里设置名称，勾选「来自我的课表」的课程（点击会自动加入课程库）、「我的自定义课程」与「官方课程」，还能补充 Agent 个人资料、开启或关闭课表查询。\n课内课程 + 课外课程可以放进同一个 Agent，实现跨课程检索与串联。',
      target: '[data-tour="agent-config"]',
      placement: 'center',
      onEnter: () => {
        closeAllModals();
        setAgentModalNew(false);
        setWorkspaceModalOpen(true);
      },
      onLeave: () => setWorkspaceModalOpen(false),
    },
    {
      id: 'settings',
      title: '模型服务设置：接入你自己的模型',
      description:
        '你只需接入对话模型；向量模型与重排模型由平台默认免费提供（个人配置可覆盖）。\n支持 DeepSeek、OpenAI、通义、智谱、Kimi、SiliconFlow、Ollama 或任意兼容接口；填写 Base URL、API Key 和模型名后点「测试连接」并设为默认，API Key 会加密保存。',
      target: '[data-tour="settings-panel"]',
      placement: 'center',
      onEnter: () => {
        closeAllModals();
        setSettingsOpen(true);
      },
      onLeave: () => setSettingsOpen(false),
    },
    {
      id: 'composer',
      title: '提问与回答：跨课程问答、引用溯源',
      description:
        '在底部输入问题：Enter 发送，Shift+Enter 换行；生成过程中可点停止。\n回答基于当前 Agent 的课程资料，用 [1][2] 标注引用并展示来源卡片（课程 / 我的课程 / 我的资料），支持 Markdown、表格、公式，可复制并使用追问。\n右上角状态胶囊显示模型是否就绪，未配置时会引导去设置。',
      target: '[data-tour="composer"]',
      placement: 'top',
      onEnter: () => closeAllModals(),
    },
    {
      id: 'done',
      title: '导览完成，开始学习吧',
      description:
        '核心入口都在左侧栏：我的课表、我的课程库、模型服务设置；也可以点「新手指引」随时重看本导览。\n现在可以新建 Agent、导入课表和资料，或者直接向当前 Agent 提问。',
      placement: 'center',
      onEnter: () => closeAllModals(),
    },
  ];

  const suggestions = useMemo(() => {
    const items: string[] = [];
    const allCourses = [
      ...(activeWorkspace?.courses || []),
      ...(activeWorkspace?.custom_courses || []),
    ];
    if (user.role === 'teacher') {
      const courseName = allCourses[0]?.name || activeWorkspace?.name || '我的课程';
      items.push('根据我的课件和讲稿，出一份本节课相关的练习作业');
      items.push('帮我批改这些作业，并统计错题情况，生成讲解报告');
      items.push('根据我的课件和讲稿，生成一份上课用的 PPT 讲稿');
      items.push(`总结《${courseName}》已发布资料的核心知识点`);
      return items.slice(0, 4);
    }
    if (activeWorkspace?.include_timetable) items.push('明天有什么课？');
    if (allCourses.length) {
      const first = allCourses[0];
      items.push(`帮我总结《${first.name}》的核心知识点`);
      if (allCourses.length > 1) {
        items.push('把这些课程之间的关联知识点串起来讲讲');
      } else {
        items.push('根据课程资料帮我出 3 道练习题');
      }
    }
    if (activeWorkspace?.notes?.length) items.push('根据我补充的资料帮我梳理重点');
    if (allCourses.length || activeWorkspace?.notes?.length) items.push('这个知识点有哪些常考的地方？');
    else items.push('在「Agent 配置」里选择课程或添加我的资料，再开始提问');
    return items.slice(0, 4);
  }, [activeWorkspace, user.role]);

  const publishAssignmentFromChat = async (messageId: ChatMessage['id'], assignmentId: number) => {
    try {
      const result = await api<{ notified: number; already_published?: boolean }>(
        `/assignments/${assignmentId}/publish`,
        { method: 'POST' },
      );
      showToast(
        result.already_published
          ? '这份作业已经发布过了'
          : `作业已发布，已通知 ${result.notified} 名学生`,
      );
      setMessages((prev) =>
        prev.map((item) =>
          item.id === messageId
            ? { ...item, meta: { ...(item.meta || {}), status: 'published', notified: result.notified } }
            : item,
        ),
      );
    } catch (err: any) {
      showToast(err.message || '发布作业失败', true);
    }
  };

  const openNotification = async (item: NotificationItem) => {
    if (!item.read) {
      try {
        const result = await api<{ unread: number }>(`/notifications/${item.id}/read`, { method: 'POST' });
        setUnreadCount(result.unread);
        setNotifications((prev) => prev.map((entry) => (entry.id === item.id ? { ...entry, read: true } : entry)));
      } catch {
        // ignore read failure
      }
    }
    setNotifyOpen(false);
    const assignmentId =
      typeof item.link?.assignment_id === 'number' ? (item.link.assignment_id as number) : null;
    if (user.role === 'teacher') {
      setTeachingOpen(true);
    } else if (assignmentId) {
      setAssignmentInitialId(assignmentId);
      setAssignmentsOpen(true);
    }
  };

  const markAllNotifications = async () => {
    try {
      await api('/notifications/read-all', { method: 'POST' });
      setUnreadCount(0);
      setNotifications((prev) => prev.map((entry) => ({ ...entry, read: true })));
    } catch (err: any) {
      showToast(err.message || '操作失败', true);
    }
  };

  const renderToolCards = (message: ChatMessage) => {
    const meta = (message.meta || {}) as Record<string, any>;
    if (meta.tool === 'assignment_generate' && meta.assignment_id) {
      const published = meta.status === 'published';
      return (
        <div className="tool-card assignment-tool-card">
          <div className="tool-card-main">
            <span className="tool-card-badge">
              <ClipboardList size={13} /> AI 作业草稿
            </span>
            <strong>{meta.assignment_title}</strong>
            <small>
              {meta.question_count} 题（单选 {meta.single_count} · 简答 {meta.short_count}）· 满分{' '}
              {meta.total_points} 分
            </small>
          </div>
          <button
            className={'btn sm ' + (published ? 'ghost' : 'primary')}
            disabled={published}
            onClick={() => void publishAssignmentFromChat(message.id, Number(meta.assignment_id))}
          >
            {published ? (
              <>
                <Check size={14} /> 已发布{meta.notified ? `（通知 ${meta.notified} 人）` : ''}
              </>
            ) : (
              <>
                <UploadCloud size={14} /> 发布给全班学生
              </>
            )}
          </button>
        </div>
      );
    }
    if (meta.tool === 'lecture_generate' && meta.deck_id) {
      return (
        <div className="tool-card lecture-tool-card">
          <div className="tool-card-main">
            <span className="tool-card-badge">
              <Presentation size={13} /> PPT 讲稿已生成
            </span>
            <strong>{meta.title}</strong>
            <small>
              {meta.slide_count} 页 · {formatBytes(meta.file_size)} · 含逐页讲稿备注（.pptx 可编辑）
            </small>
          </div>
          <div className="tool-card-actions">
            <a className="btn primary sm tool-card-link" href={`/api/lecture-decks/${meta.deck_id}/download?format=pptx`}>
              <Download size={14} /> 下载 PPT
            </a>
            <a className="btn ghost sm tool-card-link" href={`/api/lecture-decks/${meta.deck_id}/download?format=md`}>
              <FileText size={14} /> 下载讲稿
            </a>
          </div>
        </div>
      );
    }
    return null;
  };

  const statusReady = Boolean(status?.ready);

  return (
    <div className="app-shell">
      <AnimatePresence>
        {sidebarOpen && (
          <motion.div
            className="sidebar-overlay"
            initial={{ opacity: 0 }}
            animate={{ opacity: 1 }}
            exit={{ opacity: 0 }}
            onClick={() => setSidebarOpen(false)}
          />
        )}
      </AnimatePresence>

      <aside className={'sidebar' + (sidebarOpen ? ' open' : '')}>
        <div className="side-brand">
          <div className="brand-mark small">
            <GraduationCap size={19} />
          </div>
          <div>
            <strong>知课</strong>
            <span>课程学习智能助手</span>
          </div>
          <button
            className="icon-btn notify-btn"
            onClick={() => {
              setNotifyOpen((value) => !value);
              void loadNotifications();
            }}
            aria-label="消息通知"
            title="消息通知"
          >
            <Bell size={17} />
            {unreadCount > 0 && <i className="notify-badge">{unreadCount > 99 ? '99+' : unreadCount}</i>}
          </button>
          <button className="icon-btn side-close" onClick={() => setSidebarOpen(false)} aria-label="收起侧栏">
            <X size={18} />
          </button>
        </div>
        <AnimatePresence>
          {notifyOpen && (
            <motion.div
              className="notify-panel"
              initial={{ opacity: 0, y: -6 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: -6 }}
            >
              <div className="notify-head">
                <strong>
                  <Bell size={14} /> 消息通知
                </strong>
                {unreadCount > 0 && (
                  <button className="link-btn" onClick={() => void markAllNotifications()}>
                    全部已读
                  </button>
                )}
              </div>
              <div className="notify-list">
                {notifications.length === 0 && (
                  <div className="notify-empty">
                    暂无通知。老师发布作业或学生提交作业时，会在这里提醒你。
                  </div>
                )}
                {notifications.map((item) => (
                  <button
                    key={item.id}
                    className={'notify-item' + (item.read ? '' : ' unread')}
                    onClick={() => void openNotification(item)}
                  >
                    <strong>{item.title}</strong>
                    <span>{item.body}</span>
                    <small>{item.created_at}</small>
                  </button>
                ))}
              </div>
            </motion.div>
          )}
        </AnimatePresence>

        <div className="ws-switcher" data-tour="agent-switcher">
          <button className="ws-current" onClick={() => setWsMenuOpen((v) => !v)}>
            <div className="ws-icon">
              <Bot size={16} />
            </div>
            <div className="ws-current-text">
              <span className="ws-caption">当前 Agent</span>
              <strong>{activeWorkspace?.name || (workspaces.length ? '未选择' : '加载中…')}</strong>
            </div>
            <ChevronDown size={16} className={wsMenuOpen ? 'rotate' : ''} />
          </button>
          <AnimatePresence>
            {wsMenuOpen && (
              <motion.div
                className="ws-menu"
                initial={{ opacity: 0, y: -6, height: 0 }}
                animate={{ opacity: 1, y: 0, height: 'auto' }}
                exit={{ opacity: 0, y: -6, height: 0 }}
              >
                {workspaces.map((workspace) => {
                  const courseNames = [
                    ...workspace.courses.map((c) => c.name),
                    ...(workspace.custom_courses || []).map((c) => c.name),
                  ];
                  return (
                    <button
                      key={workspace.id}
                      className={'ws-menu-item' + (workspace.id === activeWsId ? ' active' : '')}
                      onClick={() => selectWorkspace(workspace.id)}
                    >
                      <span>
                        <strong>{workspace.name}</strong>
                        <small>{courseNames.join(' · ') || '未选择课程'}</small>
                      </span>
                      {workspace.id === activeWsId && <Check size={15} />}
                    </button>
                  );
                })}
                <div className="ws-menu-actions">
                  <button
                    className="ws-menu-manage"
                    onClick={() => {
                      setWsMenuOpen(false);
                      openAgentModal(true);
                    }}
                  >
                    <Plus size={14} /> 新建 Agent
                  </button>
                  <button
                    className="ws-menu-manage"
                    onClick={() => {
                      setWsMenuOpen(false);
                      openAgentModal(false);
                    }}
                  >
                    <Settings size={14} /> 配置当前 Agent
                  </button>
                </div>
              </motion.div>
            )}
          </AnimatePresence>
        </div>

        <button className="new-chat-btn" onClick={newChat} data-tour="new-chat">
          <Plus size={17} />
          <span>新对话</span>
        </button>

        <div className="side-search">
          <Search size={14} />
          <input value={search} onChange={(e) => setSearch(e.target.value)} placeholder="搜索会话…" />
        </div>

        <div className="conv-section-label">
          <span>会话</span>
          <span className="count">{activeConversations.length}</span>
        </div>
        <div className="conv-list" data-tour="conv-panel">
          {activeConversations.length === 0 && (
            <p className="side-empty">还没有会话，点击上方「新对话」开始提问。</p>
          )}
          {activeConversations.map((conv) => (
            <motion.div
              key={conv.id}
              layout
              className={'conv-item' + (conv.id === activeConvId ? ' active' : '')}
              onClick={() => openConversation(conv)}
            >
              <MessageSquare size={15} />
              <span className="conv-title">{conv.title}</span>
              <div className="conv-actions">
                <button
                  className="icon-btn tiny"
                  onClick={(event) => {
                    event.stopPropagation();
                    renameConversation(conv);
                  }}
                  aria-label="重命名会话"
                >
                  <Edit3 size={13} />
                </button>
                <button
                  className="icon-btn tiny"
                  onClick={(event) => {
                    event.stopPropagation();
                    removeConversation(conv);
                  }}
                  aria-label="删除会话"
                >
                  <Trash2 size={13} />
                </button>
              </div>
            </motion.div>
          ))}
        </div>

        <div className="side-footer">
          <button className="side-action" onClick={() => setTimetableOpen(true)}>
            <CalendarClock size={17} />
            <span>我的课表</span>
          </button>
          <button className="side-action" onClick={() => setCourseLibraryOpen(true)}>
            <Library size={17} />
            <span>我的课程库</span>
          </button>
          <button className="side-action" onClick={() => setMaterialsOpen(true)}>
            <FolderOpen size={17} />
            <span>课程资料</span>
          </button>
          {user?.role === 'student' && (
            <button
              className="side-action"
              onClick={() => {
                setAssignmentInitialId(null);
                setAssignmentsOpen(true);
              }}
            >
              <ClipboardList size={17} />
              <span>课程作业</span>
              {unreadCount > 0 && <i className="dot warn" />}
            </button>
          )}
          <button className="side-action" onClick={() => setQuizOpen(true)}>
            <ListChecks size={17} />
            <span>课程自测</span>
          </button>
          {user?.role === 'teacher' && (
            <button className="side-action" onClick={() => setTeachingOpen(true)}>
              <GraduationCap size={17} />
              <span>教师工作台</span>
            </button>
          )}
          <button className="side-action" onClick={() => setTourOpen(true)} data-tour="tour-guide">
            <Compass size={17} />
            <span>新手指引</span>
            {onboarding && !onboarding.completed && <i className="dot warn" />}
          </button>
          <button className="side-action" onClick={() => setSettingsOpen(true)}>
            <Settings size={17} />
            <span>模型服务设置</span>
            {!statusReady && <i className="dot warn" />}
          </button>
          <div className="side-user">
            <div className="avatar small">
              <UserRound size={15} />
            </div>
            <div className="side-user-text">
              <strong>{user?.id}</strong>
              <span>{user?.role || 'learner'}</span>
            </div>
            <button className="icon-btn" onClick={onLogout} aria-label="退出登录" title="退出登录">
              <LogOut size={16} />
            </button>
          </div>
        </div>
      </aside>

      <main className="chat-main">
        <header className="chat-header">
          <button className="icon-btn menu-btn" onClick={() => setSidebarOpen(true)} aria-label="打开菜单">
            <Menu size={20} />
          </button>
          <div className="chat-header-info">
            <div className="chat-header-title">
              <h1>{activeConversation?.title || activeWorkspace?.name || '新对话'}</h1>
              {status && (
                <button
                  className={'status-pill' + (statusReady ? ' ready' : ' warn')}
                  onClick={() => setSettingsOpen(true)}
                  title={statusReady ? '模型服务已就绪' : '点击配置模型服务'}
                >
                  <i />
                  {statusReady ? '模型已就绪' : '待配置模型'}
                </button>
              )}
            </div>
            <div className="chips-row">
              {activeWorkspace?.courses?.map((course) => (
                <span key={course.id} className="chip">
                  <BookOpen size={12} /> {course.name}
                </span>
              ))}
              {activeWorkspace?.custom_courses?.map((course) => (
                <span key={'custom-' + course.id} className="chip custom">
                  <Library size={12} /> {course.name}
                </span>
              ))}
              {activeWorkspace?.notes?.length ? (
                <span className="chip soft">
                  <FileText size={12} /> 我的资料 {activeWorkspace.notes.length}
                </span>
              ) : null}
              {activeWorkspace?.include_timetable && (
                <span className="chip soft">
                  <CalendarClock size={12} /> 课表
                </span>
              )}
              <button className="chip edit" onClick={() => openAgentModal(false)}>
                <Edit3 size={12} /> 配置 Agent
              </button>
            </div>
          </div>
        </header>

        <section className="messages-area">
          {!statusReady && status && (
            <motion.div className="setup-banner" initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }}>
              <AlertCircle size={18} />
              <div>
                <strong>
                  {status.missing.length === 1 && status.missing[0] === 'chat' && status.embedding_configured
                    ? '还差一步：接入对话模型'
                    : '还差一步：配置模型服务'}
                </strong>
                <p>
                  {status.missing.length === 1 && status.missing[0] === 'chat' && status.embedding_configured ? (
                    '向量与重排已由平台默认模型提供，你只需在设置里添加自己的对话模型（如 DeepSeek、通义、Ollama）并填入 API Key，即可开始 RAG 知识检索与问答。'
                  ) : (
                    <>
                      请在设置中添加
                      {status.missing.includes('chat') && '对话模型（Chat）'}
                      {status.missing.length === 2 && '和'}
                      {status.missing.includes('embedding') && '向量模型（Embedding）'}
                      ，之后即可进行 RAG 知识检索与问答。
                    </>
                  )}
                </p>
              </div>
              <button className="btn primary sm" onClick={() => setSettingsOpen(true)}>
                去设置
              </button>
            </motion.div>
          )}

          {loadingMessages ? (
            <div className="center-loading">
              <Loader2 size={22} className="spin" /> 正在加载会话…
            </div>
          ) : messages.length === 0 ? (
            <motion.div className="welcome" initial={{ opacity: 0, y: 16 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.45 }}>
              <div className="welcome-orb">
                <Sparkles size={28} />
              </div>
              <h2>今天想学点什么？</h2>
              <p className="welcome-sub">
                {activeWorkspace
                  ? (() => {
                      const total =
                        activeWorkspace.courses.length + (activeWorkspace.custom_courses?.length || 0);
                      return `正在 Agent「${activeWorkspace.name}」中学习${
                        total ? `，已连接 ${total} 门课程的知识库` : '，还没有选择课程，可先配置 Agent'
                      }`;
                    })()
                  : '新建一个 Agent，把要一起学习的课程和资料放进来'}
              </p>
              <div className="prompt-grid">
                {suggestions.map((text, index) => (
                  <motion.button
                    key={text}
                    className="prompt-card"
                    initial={{ opacity: 0, y: 14 }}
                    animate={{ opacity: 1, y: 0 }}
                    transition={{ delay: 0.08 * index }}
                    whileHover={{ y: -3 }}
                    onClick={() => send(text)}
                  >
                    <span className="prompt-index">{String(index + 1).padStart(2, '0')}</span>
                    <span>{text}</span>
                  </motion.button>
                ))}
              </div>
            </motion.div>
          ) : (
            <div className="message-stream">
              {messages.map((message, index) => (
                <motion.div
                  key={message.id}
                  className={'msg ' + message.role}
                  initial={{ opacity: 0, y: 10 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ duration: 0.22 }}
                >
                  {message.role === 'user' ? (
                    <div className="user-turn">
                      <div className="user-bubble">{message.content}</div>
                      {messageAttachmentRefs(message).length > 0 && (
                        <div className="user-attachments">
                          {messageAttachmentRefs(message).map((item, itemIndex) => (
                            <span key={`${message.id}-att-${itemIndex}`} className="user-attach-chip">
                              {attachmentIcon(item.kind)} {item.filename}
                            </span>
                          ))}
                        </div>
                      )}
                    </div>
                  ) : (
                    <div className="assistant-block">
                      <div className="assistant-avatar">
                        <Sparkles size={16} />
                      </div>
                      <div className="assistant-body">
                        <div className="assistant-head">
                          <span className="assistant-name">知课助手</span>
                          {message.mode && (
                            <span className={'mode-badge mode-' + message.mode}>{MODE_LABEL[message.mode] || message.mode}</span>
                          )}
                          {message.mode === 'setup_required' && (
                            <button className="link-btn" onClick={() => setSettingsOpen(true)}>
                              去设置模型
                            </button>
                          )}
                        </div>
                        {message.content ? (
                          <Markdown content={message.content} />
                        ) : message.streaming ? (
                          <div className="typing-indicator">
                            <span />
                            <span />
                            <span />
                          </div>
                        ) : null}
                        {message.streaming && message.content && <span className="stream-cursor" />}
                        {!message.streaming && message.role === 'assistant' && renderToolCards(message)}

                        {!message.streaming && message.citations && message.citations.length > 0 && (
                          <div className="citations">
                            <div className="citations-title">
                              <BookOpen size={14} /> 参考来源
                              <span>{message.citations.length} 条资料</span>
                            </div>
                            <div className="citation-grid">
                              {message.citations.map((citation) => (
                                <div key={`${message.id}-${citation.rank}`} className="citation-card">
                                  <div className="citation-head">
                                    <span className="cite-rank">[{citation.rank}]</span>
                                    <span className="cite-course">
                                      {citation.source_type === 'note'
                                        ? '我的资料'
                                        : citation.source_type === 'custom'
                                          ? `我的课程 · ${citation.course_name || '自定义课程'}`
                                          : citation.source_type === 'attachment'
                                            ? '对话附件'
                                            : citation.course_name || '课程资料'}
                                    </span>
                                    <span className="cite-score">相关度 {Number(citation.score).toFixed(2)}</span>
                                  </div>
                                  <strong className="cite-title">{citation.document_title}</strong>
                                  <p>{citation.snippet}</p>
                                </div>
                              ))}
                            </div>
                          </div>
                        )}

                        {!message.streaming && message.role === 'assistant' && message.content && (
                          <div className="assistant-foot">
                            <button className="msg-action" onClick={() => copyMessage(message.content)}>
                              <Copy size={13} /> 复制
                            </button>
                            {message.mode === 'refused' && (
                              <button
                                className="msg-action gap-action"
                                onClick={() => {
                                  const previous = [...messages.slice(0, index)]
                                    .reverse()
                                    .find((item) => item.role === 'user');
                                  setGapQuestion(previous?.content || '');
                                  setGapOpen(true);
                                }}
                              >
                                <Flag size={13} /> 反馈资料缺口给老师
                              </button>
                            )}
                          </div>
                        )}

                        {!message.streaming &&
                          index === messages.length - 1 &&
                          message.followups &&
                          message.followups.length > 0 && (
                            <div className="followups">
                              {message.followups.map((item) => (
                                <button key={item} className="followup-chip" onClick={() => send(item)}>
                                  {item}
                                </button>
                              ))}
                            </div>
                          )}
                      </div>
                    </div>
                  )}
                </motion.div>
              ))}
              <div ref={bottomRef} />
            </div>
          )}
        </section>

        <footer
          className={'composer-wrap' + (dragOver ? ' drag-over' : '')}
          data-tour="composer"
          onDragOver={(e) => {
            if (e.dataTransfer.types.includes('Files')) {
              e.preventDefault();
              setDragOver(true);
            }
          }}
          onDragLeave={(e) => {
            if (e.currentTarget.contains(e.relatedTarget as Node | null)) return;
            setDragOver(false);
          }}
          onDrop={(e) => {
            e.preventDefault();
            setDragOver(false);
            const files = Array.from(e.dataTransfer.files || []);
            if (files.length) uploadFiles(files);
          }}
        >
          {dragOver && (
            <div className="composer-drop-hint">
              <UploadCloud size={18} /> 松开即可上传 PDF / Word / PPT / Excel / 音频 / 视频，自动解析并用于回答
            </div>
          )}
          {(attachments.length > 0 || uploadingCount > 0) && (
            <div className="attachment-bar">
              <span className="attachment-bar-label">
                <Paperclip size={13} /> 本轮附件
              </span>
              {attachments.map((item) => (
                <span
                  key={item.id}
                  className="attach-chip"
                  title={`${item.filename} · ${attachmentSummary(item)}${
                    item.size ? ' · ' + formatBytes(item.size) : ''
                  }${item.status === 'failed' ? ' · ' + (item.error || '解析失败') : ''}`}
                >
                  <span className="attach-chip-icon">{attachmentIcon(item.kind)}</span>
                  <span className="attach-chip-name">{item.filename}</span>
                  <span className="attach-chip-meta">{attachmentSummary(item)}</span>
                  <button
                    type="button"
                    className="attach-chip-remove"
                    onClick={() => removeAttachment(item.id)}
                    disabled={sending}
                    aria-label={`移除附件 ${item.filename}`}
                    title="移除该附件"
                  >
                    <X size={12} />
                  </button>
                </span>
              ))}
              {uploadingCount > 0 && (
                <span className="attach-chip uploading">
                  <Loader2 size={13} className="spin" />
                  <span className="attach-chip-name">
                    {uploadingCount} 个文件解析中{uploadingCount > 0 ? '（音视频会转写，稍等几秒）' : ''}
                  </span>
                </span>
              )}
            </div>
          )}
          <div className="composer">
            <button
              type="button"
              className="attach-btn"
              onClick={() => fileInputRef.current?.click()}
              disabled={sending || uploadingCount > 0}
              aria-label="上传文件"
              title="上传 PDF / Word / PPT / Excel / TXT / 音频 / 视频（≤50MB）"
            >
              <Paperclip size={18} />
            </button>
            <input
              ref={fileInputRef}
              type="file"
              multiple
              hidden
              accept={ATTACHMENT_ACCEPT}
              onChange={(e) => {
                const files = Array.from(e.target.files || []);
                e.target.value = '';
                if (files.length) uploadFiles(files);
              }}
            />
            <textarea
              ref={textareaRef}
              rows={1}
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === 'Enter' && !e.shiftKey && !(e.nativeEvent as any).isComposing) {
                  e.preventDefault();
                  send();
                }
              }}
              placeholder={
                user.role === 'teacher'
                  ? '向课程 Agent 提需求：出练习作业 / 生成课堂 PPT 讲稿 / 批改作业并出讲解报告…'
                  : attachments.length > 0
                    ? `已附加 ${attachments.length} 个文件，针对它们提问，或直接发送让 AI 总结…`
                    : (activeWorkspace?.courses?.length || 0) + (activeWorkspace?.custom_courses?.length || 0) > 0
                      ? '向课程 Agent 提问，支持跨课程综合、引用溯源，也可上传课件 / 录音…'
                      : '输入问题，或先到「配置 Agent」选择课程 / 补充资料…'
              }
              maxLength={2000}
            />
            {sending ? (
              <button className="send-btn stop" onClick={stop} aria-label="停止生成">
                <Square size={15} fill="currentColor" />
              </button>
            ) : (
              <button
                className="send-btn"
                onClick={() => send()}
                disabled={!input.trim() && attachments.length === 0}
                aria-label="发送"
              >
                <ArrowUp size={18} />
              </button>
            )}
          </div>
          <p className="composer-tip">
            支持上传 PDF / Word / PPT / Excel / TXT / MD / MP3 / MP4（音视频自动转写），AI 会读懂附件并带引用作答 · Enter 发送 · Shift + Enter 换行
          </p>
        </footer>
      </main>

      <SettingsModal
        open={settingsOpen}
        onClose={() => setSettingsOpen(false)}
        onToast={showToast}
        onChanged={refreshStatus}
      />
      <WorkspaceModal
        open={workspaceModalOpen}
        onClose={() => setWorkspaceModalOpen(false)}
        workspaces={workspaces}
        activeWorkspaceId={activeWsId}
        reload={refreshWorkspaces}
        onToast={showToast}
        startWithNew={agentModalNew}
        teacher={user.role === 'teacher'}
        onOpenLibrary={() => setCourseLibraryOpen(true)}
        onSelectWorkspace={(id) => {
          setActiveWsId(id);
          window.localStorage.setItem('smart_active_workspace', String(id));
          setActiveConvId(null);
          setMessages([]);
        }}
      />
      <CourseLibraryModal
        open={courseLibraryOpen}
        onClose={() => setCourseLibraryOpen(false)}
        onToast={showToast}
        onChanged={() => {
          refreshWorkspaces().catch(() => undefined);
        }}
      />
      <TimetableModal
        open={timetableOpen}
        onClose={() => setTimetableOpen(false)}
        onToast={showToast}
        activeTab={tourTimetableTab}
      />
      <TeachingModal
        open={teachingOpen}
        onClose={() => setTeachingOpen(false)}
        onToast={showToast}
        onChanged={() => {
          refreshWorkspaces().catch(() => undefined);
        }}
      />
      <CourseMaterialsModal
        open={materialsOpen}
        onClose={() => setMaterialsOpen(false)}
        onToast={showToast}
      />
      <AssignmentsModal
        open={assignmentsOpen}
        onClose={() => setAssignmentsOpen(false)}
        onToast={showToast}
        initialAssignmentId={assignmentInitialId}
        onChanged={() => {
          void loadNotifications();
          refreshConversations().catch(() => undefined);
        }}
      />
      <GapModal
        open={gapOpen}
        courses={activeWorkspace?.courses || []}
        question={gapQuestion}
        onClose={() => setGapOpen(false)}
        onToast={showToast}
      />
      <QuizModal
        open={quizOpen}
        onClose={() => setQuizOpen(false)}
        onToast={showToast}
        workspaceId={activeWsId}
        workspaceName={activeWorkspace?.name || ''}
        hasCourses={
          (activeWorkspace?.courses?.length || 0) + (activeWorkspace?.custom_courses?.length || 0) > 0
        }
      />
      {tourOpen && <OnboardingTour steps={tourSteps} onClose={finishTour} />}
      <Toast toast={toast} />
    </div>
  );
}
