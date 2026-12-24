import { useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  BookOpen,
  CheckCircle2,
  ClipboardList,
  Copy,
  Download,
  FileText,
  FileUp,
  Flag,
  GraduationCap,
  Loader2,
  Plus,
  Save,
  Upload,
  Users,
  X,
} from 'lucide-react';
import { api, apiUpload } from './api';
import Markdown from './Markdown';

interface TeachingCourse {
  id: number;
  code: string;
  name: string;
  term: string;
  visibility: string;
  invite_code: string;
  documents: number;
  published_documents: number;
  students: number;
}

interface DocumentRow {
  id: number;
  title: string;
  doc_type: string;
  status: string;
  char_count: number;
  chunk_count?: number;
  created_at: string;
  file_name?: string;
  file_size?: number;
  has_file?: boolean;
}

interface AssignmentRow {
  id: number;
  course_id: number;
  course_name: string;
  title: string;
  status: string;
  question_count: number;
  total_points: number;
  submissions: number;
  graded: number;
  has_report: boolean;
  average_score?: number | null;
  created_at: string;
  published_at?: string | null;
}

const FILE_ACCEPT =
  '.pdf,.docx,.pptx,.xlsx,.xlsm,.csv,.tsv,.txt,.md,.markdown,.json,.html,.xml,.mp3,.wav,.m4a,.mp4,.mov,.webm';

const ASSIGNMENT_STATUS: Record<string, string> = {
  draft: '草稿',
  published: '已发布',
  closed: '已关闭',
};

function sizeLabel(size?: number): string {
  if (!size) return '';
  if (size < 1024) return `${size} B`;
  if (size < 1024 * 1024) return `${(size / 1024).toFixed(0)} KB`;
  return `${(size / 1024 / 1024).toFixed(1)} MB`;
}

interface MemberRow {
  account_id: string;
  relation: string;
  display_name: string;
  role: string;
  status: string;
}

interface GapRow {
  id: number;
  course_id: number;
  course_name: string;
  student_id: string;
  student_name: string;
  question: string;
  note: string;
  status: string;
  created_at: string;
}

function shortDate(value: string): string {
  return (value || '').replace('T', ' ').slice(0, 16);
}

const STATUS_LABELS: Record<string, string> = {
  published: '已发布',
  pending_review: '待发布',
  uploaded: '待处理',
  processing: '解析中',
  rejected: '已驳回',
  offline: '已下架',
  process_failed: '解析失败',
};

export default function TeachingModal({
  open,
  onClose,
  onToast,
  onChanged,
}: {
  open: boolean;
  onClose: () => void;
  onToast: (message: string, error?: boolean) => void;
  onChanged?: () => void;
}) {
  const [courses, setCourses] = useState<TeachingCourse[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [documents, setDocuments] = useState<DocumentRow[]>([]);
  const [members, setMembers] = useState<MemberRow[]>([]);
  const [gaps, setGaps] = useState<GapRow[]>([]);
  const [detailLoading, setDetailLoading] = useState(false);
  const [busy, setBusy] = useState('');
  const [form, setForm] = useState({ code: '', name: '', term: '2026 秋', visibility: 'enrolled' });
  const [upload, setUpload] = useState({ title: '', doc_type: 'md', content: '' });
  const [showCreate, setShowCreate] = useState(false);
  const [uploadMode, setUploadMode] = useState<'text' | 'file'>('text');
  const [uploadFile, setUploadFile] = useState<File | null>(null);
  const [fileTitle, setFileTitle] = useState('');
  const [assignments, setAssignments] = useState<AssignmentRow[]>([]);
  const [reportView, setReportView] = useState<{ title: string; md: string } | null>(null);

  const selected = useMemo(
    () => courses.find((course) => course.id === selectedId) || null,
    [courses, selectedId],
  );

  const loadCourses = async (preferId?: number | null) => {
    setLoading(true);
    try {
      const data = await api<{ courses: TeachingCourse[] }>('/teaching/courses');
      setCourses(data.courses);
      const nextId =
        preferId && data.courses.some((item) => item.id === preferId)
          ? preferId
          : selectedId && data.courses.some((item) => item.id === selectedId)
            ? selectedId
            : data.courses[0]?.id ?? null;
      setSelectedId(nextId);
    } catch (err: any) {
      onToast(err.message || '加载教师课程失败', true);
    } finally {
      setLoading(false);
    }
  };

  const loadDetail = async (courseId: number) => {
    setDetailLoading(true);
    try {
      const [docData, memberData, gapData, assignmentData] = await Promise.all([
        api<{ documents: DocumentRow[] }>(`/courses/${courseId}/documents`),
        api<{ members: MemberRow[] }>(`/courses/${courseId}/members`),
        api<{ gaps: GapRow[] }>('/teaching/gaps'),
        api<{ assignments: AssignmentRow[] }>('/assignments'),
      ]);
      setDocuments(docData.documents || []);
      setMembers(memberData.members || []);
      setGaps(gapData.gaps || []);
      setAssignments(assignmentData.assignments || []);
    } catch (err: any) {
      setDocuments([]);
      setMembers([]);
      setGaps([]);
      if (err?.status !== 403) onToast(err.message || '加载课程内容失败', true);
    } finally {
      setDetailLoading(false);
    }
  };

  const resolveGap = async (gap: GapRow) => {
    setBusy('gap-' + gap.id);
    try {
      await api(`/teaching/gaps/${gap.id}/resolve`, { method: 'POST' });
      onToast('已标记为补充解决，建议把相关资料发布到课程里');
      if (selected) await loadDetail(selected.id);
    } catch (err: any) {
      onToast(err.message || '处理失败', true);
    } finally {
      setBusy('');
    }
  };

  useEffect(() => {
    if (!open) return;
    loadCourses();
    setShowCreate(false);
    setForm({ code: '', name: '', term: '2026 秋', visibility: 'enrolled' });
    setUpload({ title: '', doc_type: 'md', content: '' });
    setUploadMode('text');
    setUploadFile(null);
    setFileTitle('');
    setReportView(null);
    setBusy('');
  }, [open]);

  useEffect(() => {
    if (!open || selectedId == null) {
      setDocuments([]);
      setMembers([]);
      setAssignments([]);
      return;
    }
    setReportView(null);
    loadDetail(selectedId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, selectedId]);

  const createCourse = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!form.code.trim() || !form.name.trim() || !form.term.trim()) {
      onToast('请填写课程代码、名称与学期', true);
      return;
    }
    setBusy('create');
    try {
      const created = await api<TeachingCourse>('/teaching/courses', {
        method: 'POST',
        body: {
          code: form.code.trim(),
          name: form.name.trim(),
          term: form.term.trim(),
          visibility: form.visibility,
        },
      });
      onToast(`课程已开设，邀请码 ${created.invite_code}`);
      setForm({ code: '', name: '', term: form.term, visibility: form.visibility });
      setShowCreate(false);
      await loadCourses(created.id);
      onChanged?.();
    } catch (err: any) {
      onToast(err.message || '开课失败', true);
    } finally {
      setBusy('');
    }
  };

  const uploadDocument = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selected) return;
    if (!upload.title.trim() || !upload.content.trim()) {
      onToast('请填写资料标题和正文内容', true);
      return;
    }
    setBusy('upload');
    try {
      const created = await api<{ id: number; status: string }>(
        `/courses/${selected.id}/documents`,
        {
          method: 'POST',
          body: {
            title: upload.title.trim(),
            doc_type: upload.doc_type,
            content: upload.content,
          },
        },
      );
      if (created.status === 'pending_review') {
        await api(`/documents/${created.id}/review`, {
          method: 'POST',
          body: { decision: 'approve' },
        });
      }
      setUpload({ title: '', doc_type: upload.doc_type, content: '' });
      onToast('资料已上传并对学生发布');
      await loadDetail(selected.id);
      await loadCourses(selected.id);
      onChanged?.();
    } catch (err: any) {
      onToast(err.message || '上传资料失败', true);
    } finally {
      setBusy('');
    }
  };

  const uploadCoursewareFile = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!selected) return;
    if (!uploadFile) {
      onToast('请先选择要上传的课件文件', true);
      return;
    }
    if (uploadFile.size > 50 * 1024 * 1024) {
      onToast('文件超过 50MB 上限', true);
      return;
    }
    setBusy('upload-file');
    try {
      const form = new FormData();
      form.append('file', uploadFile, uploadFile.name);
      if (fileTitle.trim()) form.append('title', fileTitle.trim());
      const created = await apiUpload<{ id: number; status: string; title: string }>(
        `/courses/${selected.id}/documents/file`,
        form,
      );
      if (created.status === 'pending_review') {
        await api(`/documents/${created.id}/review`, {
          method: 'POST',
          body: { decision: 'approve' },
        });
      }
      setUploadFile(null);
      setFileTitle('');
      onToast(`课件「${created.title}」已解析并发布，学生可查看解析正文并下载原文件`);
      await loadDetail(selected.id);
      await loadCourses(selected.id);
      onChanged?.();
    } catch (err: any) {
      onToast(err.message || '上传课件文件失败', true);
    } finally {
      setBusy('');
    }
  };

  const publishAssignment = async (assignment: AssignmentRow) => {
    if (!selected) return;
    setBusy('assign-' + assignment.id);
    try {
      const result = await api<{ notified: number; already_published?: boolean }>(
        `/assignments/${assignment.id}/publish`,
        { method: 'POST' },
      );
      onToast(
        result.already_published
          ? '这份作业已经发布过了'
          : `已发布并通知 ${result.notified} 名学生，学生可在「课程作业」中作答`,
      );
      await loadDetail(selected.id);
    } catch (err: any) {
      onToast(err.message || '发布作业失败', true);
    } finally {
      setBusy('');
    }
  };

  const gradeAssignment = async (assignment: AssignmentRow) => {
    setBusy('grade-' + assignment.id);
    try {
      const result = await api<{ graded: number; report_md: string; title: string }>(
        `/assignments/${assignment.id}/grade`,
        { method: 'POST' },
      );
      setReportView({ title: result.title, md: result.report_md });
      onToast(`已批改 ${result.graded} 份提交并生成讲解报告`);
      if (selected) await loadDetail(selected.id);
    } catch (err: any) {
      onToast(err.message || '批改作业失败', true);
    } finally {
      setBusy('');
    }
  };

  const viewAssignmentReport = async (assignment: AssignmentRow) => {
    setBusy('report-' + assignment.id);
    try {
      const data = await api<{ assignment: { title: string; report_md: string } }>(
        `/assignments/${assignment.id}`,
      );
      if (!data.assignment.report_md) {
        onToast('这份作业还没有生成报告，请先点「批改并生成报告」', true);
        return;
      }
      setReportView({ title: data.assignment.title, md: data.assignment.report_md });
    } catch (err: any) {
      onToast(err.message || '读取报告失败', true);
    } finally {
      setBusy('');
    }
  };

  const publishDocument = async (doc: DocumentRow) => {
    if (!selected) return;
    setBusy('doc-' + doc.id);
    try {
      await api(`/documents/${doc.id}/review`, {
        method: 'POST',
        body: { decision: 'approve' },
      });
      onToast(`「${doc.title}」已发布，学生提问时可被检索`);
      await loadDetail(selected.id);
      await loadCourses(selected.id);
    } catch (err: any) {
      onToast(err.message || '发布失败', true);
    } finally {
      setBusy('');
    }
  };

  const copyInvite = async (code: string) => {
    try {
      await navigator.clipboard.writeText(code);
      onToast(`已复制邀请码 ${code}`);
    } catch {
      onToast('复制失败，请手动记下邀请码', true);
    }
  };

  return (
    <AnimatePresence>
      {open && (
        <motion.div
          className="modal-backdrop"
          initial={{ opacity: 0 }}
          animate={{ opacity: 1 }}
          exit={{ opacity: 0 }}
          onClick={onClose}
        >
          <motion.div
            className="modal-panel wide teaching-modal"
            initial={{ y: 24, opacity: 0, scale: 0.98 }}
            animate={{ y: 0, opacity: 1, scale: 1 }}
            exit={{ y: 16, opacity: 0, scale: 0.98 }}
            transition={{ type: 'spring', damping: 24, stiffness: 280 }}
            onClick={(event) => event.stopPropagation()}
          >
            <div className="modal-head">
              <div>
                <h2>
                  <GraduationCap size={20} /> 教师工作台
                </h2>
                <p className="modal-sub">自助开课、发布课程资料；把“老师这学期的课件与要求”沉淀成学生可检索的课程知识</p>
              </div>
              <button className="icon-btn" onClick={onClose} aria-label="关闭">
                <X size={18} />
              </button>
            </div>

            <div className="teach-layout">
              <aside className="teach-side">
                <button
                  className="btn primary full sm"
                  onClick={() => setShowCreate((value) => !value)}
                >
                  <Plus size={14} /> {showCreate ? '收起开课表单' : '开设新课程'}
                </button>

                <AnimatePresence initial={false}>
                  {showCreate && (
                    <motion.form
                      className="teach-form"
                      onSubmit={createCourse}
                      initial={{ opacity: 0, height: 0 }}
                      animate={{ opacity: 1, height: 'auto' }}
                      exit={{ opacity: 0, height: 0 }}
                    >
                      <label className="field">
                        <span>课程名称 *</span>
                        <input
                          value={form.name}
                          maxLength={120}
                          placeholder="如 数据库原理"
                          onChange={(event) => setForm({ ...form, name: event.target.value })}
                        />
                      </label>
                      <div className="teach-form-row">
                        <label className="field">
                          <span>课程代码 *</span>
                          <input
                            value={form.code}
                            maxLength={32}
                            placeholder="如 DB2026"
                            onChange={(event) => setForm({ ...form, code: event.target.value })}
                          />
                        </label>
                        <label className="field">
                          <span>学期</span>
                          <input
                            value={form.term}
                            maxLength={40}
                            onChange={(event) => setForm({ ...form, term: event.target.value })}
                          />
                        </label>
                      </div>
                      <label className="field">
                        <span>加入方式</span>
                        <select
                          value={form.visibility}
                          onChange={(event) => setForm({ ...form, visibility: event.target.value })}
                        >
                          <option value="enrolled">仅凭邀请码加入（推荐）</option>
                          <option value="public">公开课（学生无需邀请码即可加入，加入后可见资料）</option>
                        </select>
                      </label>
                      <button className="btn primary sm full" type="submit" disabled={busy === 'create'}>
                        {busy === 'create' ? <Loader2 size={14} className="spin" /> : <Plus size={14} />}
                        开设课程
                      </button>
                    </motion.form>
                  )}
                </AnimatePresence>

                <div className="teach-list-head">
                  <span>我的课程</span>
                  <em>{courses.length}</em>
                </div>
                {loading && !courses.length ? (
                  <div className="empty-inline">加载中…</div>
                ) : courses.length === 0 ? (
                  <div className="empty-inline small">
                    还没有课程。点上方「开设新课程」，学生凭邀请码加入后即可问你这门课的资料。
                  </div>
                ) : (
                  <div className="teach-list">
                    {courses.map((course) => (
                      <button
                        key={course.id}
                        className={'teach-card' + (course.id === selectedId ? ' active' : '')}
                        onClick={() => setSelectedId(course.id)}
                      >
                        <strong>{course.name}</strong>
                        <small>
                          {course.code} · {course.term}
                        </small>
                        <div className="teach-card-meta">
                          <span>{course.published_documents} 份已发布资料</span>
                          <span>{course.students} 名学生</span>
                        </div>
                      </button>
                    ))}
                  </div>
                )}
              </aside>

              <section className="teach-main">
                {!selected ? (
                  <div className="adm-empty">
                    {loading ? '正在加载课程…' : '选择或创建一门课程，开始发布资料'}
                  </div>
                ) : (
                  <>
                    <div className="teach-course-head">
                      <div>
                        <h3>{selected.name}</h3>
                        <p>
                          {selected.code} · {selected.term} ·{' '}
                          {selected.visibility === 'public' ? '公开课（学生可直接加入）' : '仅邀请码加入'}
                        </p>
                      </div>
                      <span className={'adm-visibility ' + (selected.visibility === 'public' ? 'public' : 'enrolled')}>
                        {selected.visibility === 'public' ? '公开' : '仅选课'}
                      </span>
                    </div>

                    <div className="teach-invite">
                      <div>
                        <span className="teach-invite-label">
                          <GraduationCap size={13} /> 学生加入邀请码
                        </span>
                        <code>{selected.invite_code}</code>
                        <small>学生在「我的课程库 → 有课程邀请码？」输入这串码即可加入，加入后即可在你的课程资料里提问。</small>
                      </div>
                      <button
                        className="btn ghost sm"
                        onClick={() => void copyInvite(selected.invite_code)}
                      >
                        <Copy size={13} /> 复制
                      </button>
                    </div>

                    <div className="teach-upload-mode">
                      <button
                        type="button"
                        className={'teach-mode-btn' + (uploadMode === 'text' ? ' active' : '')}
                        onClick={() => setUploadMode('text')}
                      >
                        <FileText size={14} /> 在线编写文本
                      </button>
                      <button
                        type="button"
                        className={'teach-mode-btn' + (uploadMode === 'file' ? ' active' : '')}
                        onClick={() => setUploadMode('file')}
                      >
                        <FileUp size={14} /> 上传课件文件（学生可下载原文件）
                      </button>
                    </div>
                    {uploadMode === 'text' ? (
                      <form className="teach-upload" onSubmit={uploadDocument}>
                        <div className="teach-upload-head">
                          <Upload size={14} /> 发布新资料（保存后立即对学生生效并进入检索）
                        </div>
                        <div className="teach-upload-row">
                          <label className="field">
                            <span>资料标题 *</span>
                            <input
                              value={upload.title}
                              maxLength={120}
                              placeholder="如 第三章 索引与 B+ 树"
                              onChange={(event) => setUpload({ ...upload, title: event.target.value })}
                            />
                          </label>
                          <label className="field teach-doc-type">
                            <span>格式</span>
                            <select
                              value={upload.doc_type}
                              onChange={(event) => setUpload({ ...upload, doc_type: event.target.value })}
                            >
                              <option value="md">Markdown</option>
                              <option value="txt">纯文本</option>
                            </select>
                          </label>
                        </div>
                        <label className="field">
                          <span>资料正文 *</span>
                          <textarea
                            rows={4}
                            value={upload.content}
                            placeholder="粘贴讲义、课件文字、作业要求、考试范围、重点提示等；系统会自动切片，学生提问时标注出处。"
                            onChange={(event) => setUpload({ ...upload, content: event.target.value })}
                          />
                        </label>
                        <div className="teach-upload-foot">
                          <button className="btn primary sm" type="submit" disabled={busy === 'upload'}>
                            {busy === 'upload' ? <Loader2 size={14} className="spin" /> : <Save size={14} />}
                            上传并发布
                          </button>
                        </div>
                      </form>
                    ) : (
                      <form className="teach-upload" onSubmit={uploadCoursewareFile}>
                        <div className="teach-upload-head">
                          <FileUp size={14} /> 上传课件 / 讲稿文件（自动解析为可检索资料，并保留原文件供学生下载）
                        </div>
                        <div className="teach-upload-row">
                          <label className="field">
                            <span>资料标题（可选，默认用文件名）</span>
                            <input
                              value={fileTitle}
                              maxLength={120}
                              placeholder="如 第三章 死锁 课件"
                              onChange={(event) => setFileTitle(event.target.value)}
                            />
                          </label>
                          <label className="field teach-doc-type">
                            <span>选择文件 *</span>
                            <input
                              type="file"
                              accept={FILE_ACCEPT}
                              onChange={(event) => setUploadFile(event.target.files?.[0] || null)}
                            />
                          </label>
                        </div>
                        <p className="teach-upload-hint">
                          支持 PDF / Word(.docx) / PPT(.pptx) / Excel(.xlsx) / TXT / MD / CSV，以及 MP3 / MP4 等音视频（自动转写为讲稿文本），单文件 ≤50MB。发布后学生可在「课程资料」查看解析正文并下载原文件。
                        </p>
                        <div className="teach-upload-foot">
                          <button className="btn primary sm" type="submit" disabled={busy === 'upload-file' || !uploadFile}>
                            {busy === 'upload-file' ? <Loader2 size={14} className="spin" /> : <Upload size={14} />}
                            {busy === 'upload-file' ? '解析并发布中…' : '上传并发布'}
                          </button>
                          {uploadFile && (
                            <span className="teach-file-picked">
                              {uploadFile.name} · {sizeLabel(uploadFile.size)}
                            </span>
                          )}
                        </div>
                      </form>
                    )}

                    <div className="teach-section-head">
                      <span>
                        <FileText size={14} /> 课程资料
                      </span>
                      <em>{documents.length} 份</em>
                    </div>
                    {detailLoading && !documents.length ? (
                      <div className="empty-inline">加载资料中…</div>
                    ) : documents.length === 0 ? (
                      <div className="empty-inline small">还没有资料，先上传一份讲义或课程说明。</div>
                    ) : (
                      <div className="teach-docs">
                        {documents.map((doc) => (
                          <div key={doc.id} className="teach-doc">
                            <div className="teach-doc-body">
                              <strong>{doc.title}</strong>
                              <small>
                                {doc.has_file
                                  ? `${doc.file_name || '课件文件'} · ${sizeLabel(doc.file_size)} · `
                                  : ''}
                                {doc.doc_type.toUpperCase()} · {doc.char_count} 字
                                {doc.chunk_count ? ` · ${doc.chunk_count} 段切片` : ''}
                              </small>
                            </div>
                            <span className={'adm-doc-status status-' + doc.status}>
                              {STATUS_LABELS[doc.status] || doc.status}
                            </span>
                            {doc.status === 'published' && (
                              <a
                                className="btn ghost xs teach-doc-download"
                                href={`/api/documents/${doc.id}/download`}
                                download
                                title={doc.has_file ? '下载老师上传的原始课件文件' : '下载资料文本'}
                              >
                                <Download size={12} /> 下载
                              </a>
                            )}
                            {doc.status === 'pending_review' && (
                              <button
                                className="btn green xs"
                                disabled={busy === 'doc-' + doc.id}
                                onClick={() => void publishDocument(doc)}
                              >
                                <CheckCircle2 size={12} /> 发布
                              </button>
                            )}
                          </div>
                        ))}
                      </div>
                    )}

                    {(() => {
                      const courseAssignments = assignments.filter((item) => item.course_id === selected.id);
                      return (
                        <>
                          <div className="teach-section-head">
                            <span>
                              <ClipboardList size={14} /> 课程作业（AI 生成与批改）
                            </span>
                            <em>{courseAssignments.length} 份</em>
                          </div>
                          <p className="teach-upload-hint">
                            在下方课程 Agent 对话里说「根据我的课件和讲稿，出一份练习作业」生成草稿并发布；说「帮我批改这些作业，并统计错题情况，生成讲解报告」即可自动批改简答题并生成讲解报告。
                          </p>
                          {courseAssignments.length === 0 ? (
                            <div className="empty-inline small">还没有作业。打开课程 Agent，让它根据课件出一份练习作业吧。</div>
                          ) : (
                            <div className="teach-assignments">
                              {courseAssignments.map((item) => (
                                <div key={item.id} className="teach-assignment">
                                  <div className="teach-doc-body">
                                    <strong>{item.title}</strong>
                                    <small>
                                      {ASSIGNMENT_STATUS[item.status] || item.status} · {item.question_count} 题 ·{' '}
                                      {item.total_points} 分 · {item.submissions} 份提交
                                      {item.graded ? `（${item.graded} 份已批改）` : ''}
                                      {item.average_score != null ? ` · 平均 ${item.average_score} 分` : ''}
                                    </small>
                                  </div>
                                  <span className={'adm-doc-status status-' + (item.status === 'published' ? 'published' : item.status === 'draft' ? 'pending_review' : 'offline')}>
                                    {ASSIGNMENT_STATUS[item.status] || item.status}
                                  </span>
                                  {item.status === 'draft' && (
                                    <button
                                      className="btn green xs"
                                      disabled={busy === 'assign-' + item.id}
                                      onClick={() => void publishAssignment(item)}
                                    >
                                      {busy === 'assign-' + item.id ? (
                                        <Loader2 size={12} className="spin" />
                                      ) : (
                                        <Upload size={12} />
                                      )}
                                      发布并通知学生
                                    </button>
                                  )}
                                  {item.status === 'published' && item.submissions > 0 && (
                                    item.has_report ? (
                                      <button
                                        className="btn ghost xs"
                                        disabled={busy === 'report-' + item.id}
                                        onClick={() => void viewAssignmentReport(item)}
                                      >
                                        <BookOpen size={12} /> 查看讲解报告
                                      </button>
                                    ) : (
                                      <button
                                        className="btn primary xs"
                                        disabled={busy === 'grade-' + item.id}
                                        onClick={() => void gradeAssignment(item)}
                                      >
                                        {busy === 'grade-' + item.id ? (
                                          <Loader2 size={12} className="spin" />
                                        ) : (
                                          <CheckCircle2 size={12} />
                                        )}
                                        批改并生成报告
                                      </button>
                                    )
                                  )}
                                  {item.status === 'published' && item.submissions === 0 && (
                                    <span className="mini-tag">等待学生提交</span>
                                  )}
                                </div>
                              ))}
                            </div>
                          )}
                        </>
                      );
                    })()}

                    {reportView && (
                      <div className="teach-report">
                        <div className="teach-report-head">
                          <strong>
                            <ClipboardList size={14} /> 《{reportView.title}》批改与讲解报告
                          </strong>
                          <button className="icon-btn" onClick={() => setReportView(null)} aria-label="关闭报告">
                            <X size={15} />
                          </button>
                        </div>
                        <div className="teach-report-body">
                          <Markdown content={reportView.md} />
                        </div>
                      </div>
                    )}

                    <div className="teach-section-head">
                      <span>
                        <Users size={14} /> 已加入学生
                      </span>
                      <em>{members.filter((member) => member.relation === 'student').length} 人</em>
                    </div>
                    <div className="teach-members">
                      {members.length === 0 ? (
                        <span className="muted small">还没有成员，把邀请码发给学生即可。</span>
                      ) : (
                        members.map((member) => (
                          <span key={member.account_id + member.relation} className="teach-member">
                            <i>{member.display_name.slice(0, 1)}</i>
                            {member.display_name}
                            <em>{member.relation === 'teacher' ? '教师' : '学生'}</em>
                          </span>
                        ))
                      )}
                    </div>

                    {(() => {
                      const courseGaps = gaps.filter((gap) => gap.course_id === selected.id);
                      const openGaps = courseGaps.filter((gap) => gap.status === 'open');
                      return (
                        <>
                          <div className="teach-section-head">
                            <span>
                              <Flag size={14} /> 学生反馈的资料缺口
                            </span>
                            <em>{openGaps.length} 条待补充 · 共 {courseGaps.length} 条</em>
                          </div>
                          {courseGaps.length === 0 ? (
                            <div className="empty-inline small">
                              暂无反馈。学生在对话里遇到资料没覆盖的问题时，可以一键反馈到这里。
                            </div>
                          ) : (
                            <div className="teach-gaps">
                              {courseGaps.map((gap) => (
                                <div key={gap.id} className={'teach-gap' + (gap.status === 'resolved' ? ' done' : '')}>
                                  <div className="teach-gap-body">
                                    <strong>{gap.question}</strong>
                                    <small>
                                      {gap.student_name}（{gap.student_id}）· {shortDate(gap.created_at)}
                                    </small>
                                    {gap.note && <span>补充说明：{gap.note}</span>}
                                  </div>
                                  {gap.status === 'open' ? (
                                    <button
                                      className="btn primary xs"
                                      disabled={busy === 'gap-' + gap.id}
                                      onClick={() => void resolveGap(gap)}
                                    >
                                      <CheckCircle2 size={12} /> 已补充资料
                                    </button>
                                  ) : (
                                    <span className="mini-tag">已解决</span>
                                  )}
                                </div>
                              ))}
                            </div>
                          )}
                        </>
                      );
                    })()}
                  </>
                )}
              </section>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
