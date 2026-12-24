import { useEffect, useMemo, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  BookOpen,
  CalendarClock,
  FileText,
  FolderPlus,
  KeyRound,
  Library,
  Plus,
  Save,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import { api } from './api';
import type { CourseLibrary, CustomCourse } from './types';

interface FormState {
  id?: number;
  name: string;
  code: string;
  term: string;
  description: string;
  content: string;
}

const emptyForm = (): FormState => ({
  id: undefined,
  name: '',
  code: '',
  term: '',
  description: '',
  content: '',
});

export default function CourseLibraryModal({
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
  const [library, setLibrary] = useState<CourseLibrary | null>(null);
  const [loading, setLoading] = useState(false);
  const [form, setForm] = useState<FormState>(emptyForm());
  const [showForm, setShowForm] = useState(false);
  const [busy, setBusy] = useState('');
  const [joinCode, setJoinCode] = useState('');

  const load = async () => {
    setLoading(true);
    try {
      const data = await api<CourseLibrary>('/course-library');
      setLibrary(data);
      return data;
    } catch (err: any) {
      onToast(err.message || '加载课程库失败', true);
      return null;
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!open) return;
    load();
    setForm(emptyForm());
    setShowForm(false);
    setBusy('');
    setJoinCode('');
  }, [open]);

  const custom = library?.custom || [];
  const suggestions = library?.timetable_suggestions || [];
  const official = library?.official || [];

  const existingNames = useMemo(
    () => new Set([...official.map((c) => c.name), ...custom.map((c) => c.name)]),
    [official, custom],
  );

  const startCreate = () => {
    setForm(emptyForm());
    setShowForm(true);
  };

  const startEdit = (course: CustomCourse) => {
    setForm({
      id: course.id,
      name: course.name,
      code: course.code || '',
      term: course.term || '',
      description: course.description || '',
      content: course.content || '',
    });
    setShowForm(true);
  };

  const saveCourse = async () => {
    if (!form.name.trim()) {
      onToast('请填写课程名称', true);
      return;
    }
    setBusy('save');
    try {
      const payload = {
        name: form.name.trim(),
        code: form.code.trim(),
        term: form.term.trim(),
        description: form.description.trim(),
        content: form.content,
      };
      if (form.id) {
        await api(`/custom-courses/${form.id}`, { method: 'PUT', body: payload });
        onToast('自定义课程已更新');
      } else {
        await api('/custom-courses', { method: 'POST', body: payload });
        onToast('自定义课程已创建');
      }
      await load();
      onChanged();
      setForm(emptyForm());
      setShowForm(false);
    } catch (err: any) {
      onToast(err.message || '保存自定义课程失败', true);
    } finally {
      setBusy('');
    }
  };

  const removeCourse = async (course: CustomCourse) => {
    if (!window.confirm(`确定删除自定义课程「${course.name}」吗？\n它包含的资料会一并删除，并从所有 Agent 中移出。`)) return;
    setBusy('del-' + course.id);
    try {
      await api(`/custom-courses/${course.id}`, { method: 'DELETE' });
      await load();
      onChanged();
      if (form.id === course.id) {
        setShowForm(false);
        setForm(emptyForm());
      }
      onToast('自定义课程已删除');
    } catch (err: any) {
      onToast(err.message || '删除失败', true);
    } finally {
      setBusy('');
    }
  };

  const addTimetableCourse = async (name: string) => {
    setBusy('tt-' + name);
    try {
      const created = await api<CustomCourse>('/custom-courses', {
        method: 'POST',
        body: { name, description: '来自我的课表', content: '' },
      });
      await load();
      onChanged();
      onToast(`已把「${created.name}」加入我的课程库，可在 Agent 配置中选择`);
    } catch (err: any) {
      onToast(err.message || '添加失败', true);
    } finally {
      setBusy('');
    }
  };

  const joinByCode = async () => {
    const code = joinCode.trim();
    if (!code) {
      onToast('请输入老师提供的课程邀请码', true);
      return;
    }
    setBusy('join-code');
    try {
      const data = await api<{ course: { name: string }; already_member: boolean }>('/courses/join', {
        method: 'POST',
        body: { code },
      });
      onToast(
        data.already_member
          ? `你已经是「${data.course.name}」的成员`
          : `已加入课程「${data.course.name}」，可在 Agent 配置中勾选它`,
      );
      setJoinCode('');
      await load();
      onChanged();
    } catch (err: any) {
      onToast(err.message || '加入课程失败', true);
    } finally {
      setBusy('');
    }
  };

  const joinPublic = async (course: { id: number; name: string }) => {
    setBusy('join-' + course.id);
    try {
      await api('/courses/join', { method: 'POST', body: { course_id: course.id } });
      onToast(`已加入公开课「${course.name}」，可在 Agent 配置中勾选它`);
      await load();
      onChanged();
    } catch (err: any) {
      onToast(err.message || '加入课程失败', true);
    } finally {
      setBusy('');
    }
  };

  return (
    <AnimatePresence>
      {open && (
        <motion.div className="modal-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
          <motion.div
            className="modal-panel wide library-modal"
            initial={{ y: 24, opacity: 0, scale: 0.98 }}
            animate={{ y: 0, opacity: 1, scale: 1 }}
            exit={{ y: 16, opacity: 0, scale: 0.98 }}
            transition={{ type: 'spring', damping: 24, stiffness: 280 }}
            onClick={(event) => event.stopPropagation()}
          >
            <div className="modal-head">
              <div>
                <h2>
                  <Library size={20} /> 我的课程库
                </h2>
                <p className="modal-sub">管理自定义课程与资料；教师课程需先加入（邀请码或直接加入公开课），加入后才能查看资料、作业并使用课程 Agent</p>
              </div>
              <button className="icon-btn" onClick={onClose} aria-label="关闭">
                <X size={18} />
              </button>
            </div>

            <div className="library-layout" data-tour="course-library">
              <aside className="library-side">
                <div className="section-label">
                  <BookOpen size={15} /> 官方课程 <em className="muted">（老师 / 平台发布，{official.length} 门）</em>
                </div>

                <div className="join-by-code">
                  <div className="join-code-caption">
                    <KeyRound size={13} /> 有老师给的课程邀请码？
                  </div>
                  <div className="join-code-row">
                    <input
                      value={joinCode}
                      onChange={(event) => setJoinCode(event.target.value.toUpperCase())}
                      placeholder="8 位邀请码"
                      maxLength={12}
                      onKeyDown={(event) => {
                        if (event.key === 'Enter') {
                          event.preventDefault();
                          void joinByCode();
                        }
                      }}
                    />
                    <button
                      className="btn primary sm"
                      disabled={busy === 'join-code' || !joinCode.trim()}
                      onClick={() => void joinByCode()}
                    >
                      {busy === 'join-code' ? '加入中…' : '加入'}
                    </button>
                  </div>
                </div>

                {loading && !library ? (
                  <div className="empty-inline">加载中…</div>
                ) : official.length === 0 ? (
                  <div className="empty-inline">暂无可查看的官方课程</div>
                ) : (
                  <div className="library-official">
                    {official.map((course) => (
                      <div key={course.id} className="library-official-item">
                        <div className="official-item-head">
                          <strong>{course.name}</strong>
                          {course.joined ? (
                            <span className="mini-tag">已加入</span>
                          ) : course.visibility === 'public' ? (
                            <span className="mini-tag ghost">公开课</span>
                          ) : (
                            <span className="mini-tag soft">需邀请码</span>
                          )}
                        </div>
                        <small>
                          {course.code} · {course.term}
                        </small>
                        {!course.joined && course.can_join && (
                          <button
                            className="btn ghost xs join-public-btn"
                            disabled={busy === 'join-' + course.id}
                            onClick={() => void joinPublic(course)}
                          >
                            <Plus size={12} /> {busy === 'join-' + course.id ? '加入中…' : '直接加入公开课'}
                          </button>
                        )}
                      </div>
                    ))}
                  </div>
                )}

                <div className="section-label spaced">
                  <CalendarClock size={15} /> 课表识别出的课程
                  <em className="muted">（{suggestions.length} 门）</em>
                </div>
                {suggestions.length === 0 ? (
                  <p className="muted small">
                    {library ? '课表中的课程都已加入课程库，或在「我的课表」中导入新课表后会自动出现在这里。' : '加载中…'}
                  </p>
                ) : (
                  <div className="suggestion-list">
                    {suggestions
                      .filter((name) => !existingNames.has(name))
                      .map((name) => (
                        <button
                          key={name}
                          className="suggestion-item"
                          disabled={busy === 'tt-' + name}
                          onClick={() => addTimetableCourse(name)}
                        >
                          <span>
                            <strong>{name}</strong>
                            <small>识别自你的课表，点击加入我的课程库</small>
                          </span>
                          <Plus size={15} />
                        </button>
                      ))}
                  </div>
                )}
              </aside>

              <section className="library-main">
                <div className="library-main-head">
                  <div className="section-label">
                    <Sparkles size={15} /> 我的自定义课程
                    <em className="muted">（{custom.length} 门）</em>
                  </div>
                  <button className="btn primary sm" onClick={startCreate}>
                    <FolderPlus size={14} /> 新建自定义课程
                  </button>
                </div>

                <AnimatePresence initial={false}>
                  {showForm && (
                    <motion.div
                      className="custom-course-form"
                      initial={{ opacity: 0, height: 0, y: -6 }}
                      animate={{ opacity: 1, height: 'auto', y: 0 }}
                      exit={{ opacity: 0, height: 0, y: -6 }}
                    >
                      <div className="form-grid three">
                        <label className="field">
                          <span>课程名称 *</span>
                          <input
                            value={form.name}
                            maxLength={60}
                            placeholder="例如：机器学习导论 / 考研英语"
                            onChange={(e) => setForm({ ...form, name: e.target.value })}
                          />
                        </label>
                        <label className="field">
                          <span>课程代码</span>
                          <input
                            value={form.code}
                            maxLength={40}
                            placeholder="可选，例如 ML101"
                            onChange={(e) => setForm({ ...form, code: e.target.value })}
                          />
                        </label>
                        <label className="field">
                          <span>学期 / 标签</span>
                          <input
                            value={form.term}
                            maxLength={40}
                            placeholder="可选，例如 2026 秋 / 课外"
                            onChange={(e) => setForm({ ...form, term: e.target.value })}
                          />
                        </label>
                      </div>
                      <label className="field">
                        <span>简介</span>
                        <input
                          value={form.description}
                          maxLength={300}
                          placeholder="一句话说明这门课的内容或你学习它的目的"
                          onChange={(e) => setForm({ ...form, description: e.target.value })}
                        />
                      </label>
                      <label className="field">
                        <span>课程资料 / 我的笔记</span>
                        <textarea
                          rows={6}
                          value={form.content}
                          placeholder={
                            '粘贴课程大纲、课堂笔记、教材摘录、老师补充材料…\n保存后会自动切片；加入 Agent 后提问时会被检索并标注引用来源。'
                          }
                          onChange={(e) => setForm({ ...form, content: e.target.value })}
                        />
                      </label>
                      <div className="custom-course-form-foot">
                        <button
                          className="btn ghost sm"
                          onClick={() => {
                            setShowForm(false);
                            setForm(emptyForm());
                          }}
                        >
                          取消
                        </button>
                        <button className="btn primary sm" disabled={busy === 'save'} onClick={saveCourse}>
                          <Save size={14} /> {busy === 'save' ? '保存中…' : form.id ? '保存修改' : '创建课程'}
                        </button>
                      </div>
                    </motion.div>
                  )}
                </AnimatePresence>

                {custom.length === 0 ? (
                  <div className="empty-inline">
                    还没有自定义课程。点击「新建自定义课程」，把你的课外课程、竞赛/考研内容或老师发的补充资料建成一门课。
                  </div>
                ) : (
                  <div className="custom-course-list">
                    {custom.map((course) => (
                      <motion.div
                        key={course.id}
                        layout
                        className="custom-course-card"
                        initial={{ opacity: 0, y: 8 }}
                        animate={{ opacity: 1, y: 0 }}
                      >
                        <div className="custom-course-body">
                          <div className="custom-course-title">
                            <strong>{course.name}</strong>
                            {course.code && <span className="mini-tag">{course.code}</span>}
                            {course.term && <span className="mini-tag soft">{course.term}</span>}
                            <span className="mini-tag ghost">
                              <FileText size={11} /> {course.chunk_count > 0 ? `${course.chunk_count} 段资料` : '暂无资料'}
                            </span>
                          </div>
                          {course.description && <p>{course.description}</p>}
                          {course.content ? (
                            <small>{course.content.slice(0, 110)}{course.content.length > 110 ? '…' : ''}</small>
                          ) : (
                            <small className="muted">还没有资料内容，点击编辑粘贴笔记后即可被 Agent 检索</small>
                          )}
                        </div>
                        <div className="custom-course-actions">
                          <button className="btn ghost xs" onClick={() => startEdit(course)}>
                            编辑
                          </button>
                          <button
                            className="icon-btn danger"
                            disabled={busy === 'del-' + course.id}
                            onClick={() => removeCourse(course)}
                            aria-label="删除自定义课程"
                          >
                            <Trash2 size={15} />
                          </button>
                        </div>
                      </motion.div>
                    ))}
                  </div>
                )}
              </section>
            </div>

            <div className="modal-foot sticky">
              <span className="muted small">自定义课程仅你自己可见；官方课程由平台或任课教师发布，输入邀请码或加入公开课即可使用。</span>
              <span className="spacer" />
              <button className="btn ghost" onClick={onClose}>
                完成
              </button>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
