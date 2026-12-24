import { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  BookOpen,
  Bot,
  CalendarClock,
  Check,
  FileText,
  FolderKanban,
  Library,
  Plus,
  Save,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import { api } from './api';
import type { CourseLibrary, CustomCourse, Workspace } from './types';

interface Draft {
  id?: number;
  name: string;
  course_ids: number[];
  custom_course_ids: number[];
  include_timetable: boolean;
}

export default function WorkspaceModal({
  open,
  onClose,
  workspaces,
  activeWorkspaceId,
  reload,
  onToast,
  onSelectWorkspace,
  startWithNew = false,
  onOpenLibrary,
  teacher = false,
}: {
  open: boolean;
  onClose: () => void;
  workspaces: Workspace[];
  activeWorkspaceId: number | null;
  reload: () => Promise<Workspace[]>;
  onToast: (message: string, error?: boolean) => void;
  onSelectWorkspace: (id: number) => void;
  startWithNew?: boolean;
  onOpenLibrary?: () => void;
  teacher?: boolean;
}) {
  const [library, setLibrary] = useState<CourseLibrary | null>(null);
  const [loadingLibrary, setLoadingLibrary] = useState(false);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [noteTitle, setNoteTitle] = useState('');
  const [noteContent, setNoteContent] = useState('');
  const [busy, setBusy] = useState('');
  const [showNoteForm, setShowNoteForm] = useState(false);
  const [quickOpen, setQuickOpen] = useState(false);
  const [quickName, setQuickName] = useState('');
  const [quickContent, setQuickContent] = useState('');

  const loadLibrary = async () => {
    setLoadingLibrary(true);
    try {
      const data = await api<CourseLibrary>('/course-library');
      setLibrary(data);
      return data;
    } catch (err: any) {
      onToast(err.message || '加载课程库失败', true);
      return null;
    } finally {
      setLoadingLibrary(false);
    }
  };

  useEffect(() => {
    if (!open) return;
    loadLibrary();
    if (startWithNew || workspaces.length === 0) {
      setDraft({ name: '', course_ids: [], custom_course_ids: [], include_timetable: true });
    } else {
      const target = workspaces.find((w) => w.id === activeWorkspaceId) || workspaces[0];
      setDraft({
        id: target.id,
        name: target.name,
        course_ids: [...target.course_ids],
        custom_course_ids: [...(target.custom_course_ids || [])],
        include_timetable: target.include_timetable,
      });
    }
    setShowNoteForm(false);
    setQuickOpen(false);
    setQuickName('');
    setQuickContent('');
  }, [open]);

  useEffect(() => {
    if (!open || !draft?.id) return;
    const target = workspaces.find((w) => w.id === draft.id);
    if (target) {
      setDraft((prev) =>
        prev && prev.id === target.id
          ? {
              ...prev,
              name: target.name,
              course_ids: [...target.course_ids],
              custom_course_ids: [...(target.custom_course_ids || [])],
              include_timetable: target.include_timetable,
            }
          : prev,
      );
    }
  }, [workspaces]);

  const selectWorkspace = (workspace: Workspace) => {
    setDraft({
      id: workspace.id,
      name: workspace.name,
      course_ids: [...workspace.course_ids],
      custom_course_ids: [...(workspace.custom_course_ids || [])],
      include_timetable: workspace.include_timetable,
    });
    setShowNoteForm(false);
    setQuickOpen(false);
  };

  const startNew = () => {
    if (teacher) {
      onToast('教师端 Agent 按所授课程自动创建（一门课一个 Agent），无需手动新建', true);
      return;
    }
    setDraft({ name: '', course_ids: [], custom_course_ids: [], include_timetable: true });
    setShowNoteForm(false);
    setQuickOpen(false);
    setQuickName('');
    setQuickContent('');
  };

  const toggleCourse = (courseId: number) => {
    if (!draft || teacher) return;
    setDraft({
      ...draft,
      course_ids: draft.course_ids.includes(courseId)
        ? draft.course_ids.filter((id) => id !== courseId)
        : [...draft.course_ids, courseId],
    });
  };

  const toggleCustomCourse = (courseId: number) => {
    if (!draft) return;
    setDraft({
      ...draft,
      custom_course_ids: draft.custom_course_ids.includes(courseId)
        ? draft.custom_course_ids.filter((id) => id !== courseId)
        : [...draft.custom_course_ids, courseId],
    });
  };

  const addTimetableCourse = async (name: string) => {
    if (!draft || busy) return;
    setBusy('tt-' + name);
    try {
      const created = await api<CustomCourse>('/custom-courses', {
        method: 'POST',
        body: { name, description: '来自我的课表', content: '' },
      });
      await loadLibrary();
      setDraft((prev) =>
        prev
          ? {
              ...prev,
              custom_course_ids: prev.custom_course_ids.includes(created.id)
                ? prev.custom_course_ids
                : [...prev.custom_course_ids, created.id],
            }
          : prev,
      );
      onToast(`已把课表课程「${name}」加入我的课程库并选中`);
    } catch (err: any) {
      onToast(err.message || '添加课表课程失败', true);
    } finally {
      setBusy('');
    }
  };

  const quickCreateCustomCourse = async () => {
    if (!draft) return;
    if (!quickName.trim()) {
      onToast('请填写自定义课程名称', true);
      return;
    }
    setBusy('quick');
    try {
      const created = await api<CustomCourse>('/custom-courses', {
        method: 'POST',
        body: {
          name: quickName.trim(),
          description: '自定义课程',
          content: quickContent,
        },
      });
      await loadLibrary();
      setDraft((prev) =>
        prev
          ? { ...prev, custom_course_ids: [...new Set([...prev.custom_course_ids, created.id])] }
          : prev,
      );
      setQuickName('');
      setQuickContent('');
      setQuickOpen(false);
      onToast(`自定义课程「${created.name}」已创建并选中`);
    } catch (err: any) {
      onToast(err.message || '创建自定义课程失败', true);
    } finally {
      setBusy('');
    }
  };

  const save = async () => {
    if (!draft) return;
    if (!draft.name.trim()) {
      onToast('请填写 Agent 名称', true);
      return;
    }
    setBusy('save');
    try {
      const payload = {
        name: draft.name.trim(),
        course_ids: draft.course_ids,
        custom_course_ids: draft.custom_course_ids,
        include_timetable: draft.include_timetable,
      };
      const saved = draft.id
        ? await api<Workspace>(`/workspaces/${draft.id}`, { method: 'PUT', body: payload })
        : await api<Workspace>('/workspaces', { method: 'POST', body: payload });
      await reload();
      setDraft({
        id: saved.id,
        name: saved.name,
        course_ids: [...saved.course_ids],
        custom_course_ids: [...(saved.custom_course_ids || [])],
        include_timetable: saved.include_timetable,
      });
      onSelectWorkspace(saved.id);
      onToast(draft.id ? 'Agent 配置已更新' : 'Agent 已创建，开始向它提问吧');
      if (!draft.id) onClose();
    } catch (err: any) {
      onToast(err.message || '保存失败', true);
    } finally {
      setBusy('');
    }
  };

  const removeWorkspace = async () => {
    if (!draft?.id || teacher) return;
    const name = draft.name;
    if (!window.confirm(`确定删除 Agent「${name}」吗？其中的会话和个人资料会一并删除。`)) return;
    setBusy('delete');
    try {
      await api(`/workspaces/${draft.id}`, { method: 'DELETE' });
      const list = await reload();
      onToast('Agent 已删除');
      const next = list.find((w) => w.id !== draft.id) || list[0];
      if (next) {
        selectWorkspace(next);
        onSelectWorkspace(next.id);
      } else {
        setDraft({ name: '', course_ids: [], custom_course_ids: [], include_timetable: true });
      }
    } catch (err: any) {
      onToast(err.message || '删除失败', true);
    } finally {
      setBusy('');
    }
  };

  const current = workspaces.find((w) => w.id === draft?.id);
  const official = library?.official || [];
  const customCourses = library?.custom || [];
  const suggestions = library?.timetable_suggestions || [];

  const addNote = async () => {
    if (!draft?.id) return;
    if (!noteTitle.trim() || !noteContent.trim()) {
      onToast('请填写资料标题和内容', true);
      return;
    }
    setBusy('note');
    try {
      await api(`/workspaces/${draft.id}/notes`, {
        method: 'POST',
        body: { title: noteTitle.trim(), content: noteContent.trim() },
      });
      setNoteTitle('');
      setNoteContent('');
      setShowNoteForm(false);
      await reload();
      onToast('资料已加入 Agent，提问时会自动参与检索');
    } catch (err: any) {
      onToast(err.message || '保存资料失败', true);
    } finally {
      setBusy('');
    }
  };

  const deleteNote = async (noteId: number) => {
    if (!window.confirm('确定删除这份个人资料吗？')) return;
    setBusy('note-' + noteId);
    try {
      await api(`/notes/${noteId}`, { method: 'DELETE' });
      await reload();
      onToast('资料已删除');
    } catch (err: any) {
      onToast(err.message || '删除失败', true);
    } finally {
      setBusy('');
    }
  };

  const totalSelected = (draft?.course_ids.length || 0) + (draft?.custom_course_ids.length || 0);

  return (
    <AnimatePresence>
      {open && (
        <motion.div className="modal-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
          <motion.div
            className="modal-panel wide ws-modal"
            initial={{ y: 24, opacity: 0, scale: 0.98 }}
            animate={{ y: 0, opacity: 1, scale: 1 }}
            exit={{ y: 16, opacity: 0, scale: 0.98 }}
            transition={{ type: 'spring', damping: 24, stiffness: 280 }}
            onClick={(event) => event.stopPropagation()}
          >
            <div className="modal-head">
              <div>
                <h2>{teacher ? '课程 Agent' : 'Agent 配置'}</h2>
                <p className="modal-sub">
                  {teacher
                    ? '教师端每门所授课程对应一个独立 Agent，只基于该课程资料工作（不跨课程组合）'
                    : '选择一起学习的课程与资料，配置专属课程 Agent'}
                </p>
              </div>
              <button className="icon-btn" onClick={onClose} aria-label="关闭">
                <X size={18} />
              </button>
            </div>

            <div className="ws-layout">
              <aside className="ws-side">
                {workspaces.map((workspace) => (
                  <button
                    key={workspace.id}
                    className={'ws-item' + (draft?.id === workspace.id ? ' active' : '')}
                    onClick={() => selectWorkspace(workspace)}
                  >
                    <Bot size={16} />
                    <span className="ws-item-name">{workspace.name}</span>
                    <span className="ws-item-count">
                      {workspace.courses.length + (workspace.custom_courses?.length || 0)} 门
                    </span>
                  </button>
                ))}
                {!teacher && (
                  <button className="btn ghost full" onClick={startNew}>
                    <Plus size={15} /> 新建 Agent
                  </button>
                )}
              </aside>

              <section className="ws-editor" data-tour="agent-config">
                {draft ? (
                  <>
                    <label className="field">
                      <span>Agent 名称</span>
                      <input
                        value={draft.name}
                        maxLength={60}
                        placeholder={teacher ? '例如：数据库原理' : '例如：数据库 × 数据结构 交叉学习 Agent'}
                        onChange={(e) => setDraft({ ...draft, name: e.target.value })}
                      />
                    </label>

                    {teacher && (
                      <div className="ws-teacher-note">
                        <Bot size={15} />
                        <div>
                          <strong>这个 Agent 已绑定你讲授的课程</strong>
                          <span>
                            可以直接让它出练习作业、批改作业并生成讲解报告、生成上课用 PPT 讲稿，也可以和学生一样针对本课程资料提问。
                          </span>
                        </div>
                      </div>
                    )}

                    {!teacher && suggestions.length > 0 && (
                      <div className="ws-group">
                        <div className="section-label">
                          <Sparkles size={15} /> 来自我的课表
                          <em className="muted">（点击后会加入我的课程库并自动勾选）</em>
                        </div>
                        <div className="tt-suggestion-chips">
                          {suggestions.map((name) => (
                            <button
                              key={name}
                              className="tt-suggestion"
                              disabled={busy === 'tt-' + name}
                              onClick={() => addTimetableCourse(name)}
                            >
                              <CalendarClock size={13} />
                              <span>{name}</span>
                              <Plus size={13} />
                            </button>
                          ))}
                        </div>
                      </div>
                    )}

                    {!teacher && (
                    <div className="ws-group">
                      <div className="ws-group-head">
                        <div className="section-label">
                          <Library size={15} /> 我的自定义课程
                          <em className="muted">（课外课程、自学内容、个人资料库）</em>
                        </div>
                        <div className="ws-group-actions">
                          <button
                            className="link-btn"
                            onClick={() => {
                              setQuickOpen((v) => !v);
                              setQuickName('');
                              setQuickContent('');
                            }}
                          >
                            <Plus size={13} /> 快速新建
                          </button>
                          {onOpenLibrary && (
                            <button
                              className="link-btn"
                              onClick={() => {
                                onClose();
                                onOpenLibrary();
                              }}
                            >
                              打开课程库
                            </button>
                          )}
                        </div>
                      </div>

                      {customCourses.length === 0 && !loadingLibrary ? (
                        <div className="empty-inline small">
                          还没有自定义课程。点「快速新建」添加一门课外课程（例如考研英语、机器学习导论），或到「课程库」粘贴资料。
                        </div>
                      ) : (
                        <div className="course-checks">
                          {customCourses.map((course) => {
                            const checked = draft.custom_course_ids.includes(course.id);
                            return (
                              <button
                                key={course.id}
                                className={'course-check custom' + (checked ? ' checked' : '')}
                                onClick={() => toggleCustomCourse(course.id)}
                              >
                                <span className="check-box">{checked && <Check size={13} />}</span>
                                <span className="course-check-body">
                                  <strong>{course.name}</strong>
                                  <small>
                                    {[course.code, course.term, course.chunk_count > 0 ? `${course.chunk_count} 段资料` : '暂无资料']
                                      .filter(Boolean)
                                      .join(' · ') || '我的课程'}
                                  </small>
                                </span>
                              </button>
                            );
                          })}
                        </div>
                      )}

                      <AnimatePresence initial={false}>
                        {quickOpen && (
                          <motion.div
                            className="quick-course-form"
                            initial={{ opacity: 0, height: 0 }}
                            animate={{ opacity: 1, height: 'auto' }}
                            exit={{ opacity: 0, height: 0 }}
                          >
                            <input
                              value={quickName}
                              maxLength={60}
                              placeholder="自定义课程名称，例如：机器学习导论"
                              onChange={(e) => setQuickName(e.target.value)}
                            />
                            <textarea
                              rows={3}
                              value={quickContent}
                              placeholder="粘贴这门课的资料 / 笔记 / 大纲（可留空，之后到课程库补充）"
                              onChange={(e) => setQuickContent(e.target.value)}
                            />
                            <div className="note-form-actions">
                              <button className="btn ghost sm" onClick={() => setQuickOpen(false)}>
                                取消
                              </button>
                              <button
                                className="btn primary sm"
                                disabled={busy === 'quick'}
                                onClick={quickCreateCustomCourse}
                              >
                                {busy === 'quick' ? '创建中…' : '创建并选中'}
                              </button>
                            </div>
                          </motion.div>
                        )}
                      </AnimatePresence>
                    </div>
                    )}

                    <div className="ws-group">
                      <div className="section-label">
                        <BookOpen size={15} /> {teacher ? '讲授课程（自动绑定）' : '官方课程'}
                        <em className="muted">
                          {teacher ? '（教师课程 Agent 固定对应这一门课，不与其他课程混合）' : '（管理员 / 任课教师发布，支持跨课程提问）'}
                        </em>
                      </div>
                      {official.length === 0 ? (
                        <div className="empty-inline small">
                          {loadingLibrary ? '正在加载课程…' : '当前账号没有可见的官方课程，可以先添加自定义课程。'}
                        </div>
                      ) : (
                        <div className="course-checks">
                          {official.map((course) => {
                            const checked = draft.course_ids.includes(course.id);
                            const selectable = teacher || course.joined === true;
                            return (
                              <button
                                key={course.id}
                                className={
                                  'course-check' +
                                  (checked ? ' checked' : '') +
                                  (teacher || !selectable ? ' locked' : '')
                                }
                                onClick={() => selectable && toggleCourse(course.id)}
                                title={selectable ? undefined : '请先在「我的课程库」加入这门课程'}
                              >
                                <span className="check-box">{checked && <Check size={13} />}</span>
                                <span className="course-check-body">
                                  <strong>{course.name}</strong>
                                  <small>
                                    {course.code} · {course.term} · {course.visibility === 'public' ? '公开课' : '成员课'}
                                    {!selectable ? ' · 未加入，请先在「我的课程库」加入' : ''}
                                  </small>
                                </span>
                              </button>
                            );
                          })}
                        </div>
                      )}
                    </div>

                    {!teacher && (
                      <label className="switch-row">
                        <input
                          type="checkbox"
                          checked={draft.include_timetable}
                          onChange={(e) => setDraft({ ...draft, include_timetable: e.target.checked })}
                        />
                        <span className="switch-box" />
                        <span>
                          <CalendarClock size={15} /> 在该 Agent 中启用「我的课表」查询
                          <em className="muted">例如问“明天有什么课”</em>
                        </span>
                      </label>
                    )}

                    <div className="ws-summary">
                      <FolderKanban size={14} /> {teacher ? '绑定课程' : '已选'} {totalSelected} 门课程
                      {!teacher && totalSelected === 0 && (
                        <span className="muted">（未选课程时只能查课表或补充个人资料）</span>
                      )}
                    </div>

                    {draft.id && (
                      <div className="notes-block">
                        <div className="section-label">
                          <FileText size={15} /> {teacher ? '备课补充资料' : 'Agent 个人资料'}
                          <em className="muted">
                            {teacher
                              ? '（讲稿要点、课堂补充说明，只在本课程 Agent 内生效）'
                              : '（补充笔记、老师发的材料，检索时与课程资料一起生效）'}
                          </em>
                        </div>
                        {current?.notes?.length ? (
                          <ul className="note-list">
                            {current.notes.map((note) => (
                              <li key={note.id} className="note-item">
                                <div>
                                  <strong>{note.title}</strong>
                                  <p>
                                    {note.content.slice(0, 80)}
                                    {note.content.length > 80 ? '…' : ''}
                                  </p>
                                </div>
                                <button
                                  className="icon-btn danger"
                                  disabled={busy === 'note-' + note.id}
                                  onClick={() => deleteNote(note.id)}
                                  aria-label="删除资料"
                                >
                                  <Trash2 size={15} />
                                </button>
                              </li>
                            ))}
                          </ul>
                        ) : (
                          <p className="muted small">还没有个人资料。</p>
                        )}
                        {showNoteForm ? (
                          <div className="note-form">
                            <input
                              placeholder="资料标题，例如：我的课堂笔记 / 老师补充说明"
                              value={noteTitle}
                              onChange={(e) => setNoteTitle(e.target.value)}
                            />
                            <textarea
                              rows={3}
                              placeholder="粘贴笔记内容，保存后会自动切片并写入向量库"
                              value={noteContent}
                              onChange={(e) => setNoteContent(e.target.value)}
                            />
                            <div className="note-form-actions">
                              <button className="btn ghost sm" onClick={() => setShowNoteForm(false)}>
                                取消
                              </button>
                              <button className="btn primary sm" disabled={busy === 'note'} onClick={addNote}>
                                {busy === 'note' ? '保存中…' : '保存资料'}
                              </button>
                            </div>
                          </div>
                        ) : (
                          <button className="btn ghost sm" onClick={() => setShowNoteForm(true)}>
                            <Plus size={14} /> 添加个人资料
                          </button>
                        )}
                      </div>
                    )}

                    <div className="modal-foot sticky">
                      {draft.id && !teacher && (
                        <button className="btn danger" disabled={busy === 'delete'} onClick={removeWorkspace}>
                          <Trash2 size={15} /> {busy === 'delete' ? '删除中…' : '删除 Agent'}
                        </button>
                      )}
                      <span className="spacer" />
                      <button className="btn ghost" onClick={onClose}>
                        {teacher ? '关闭' : '取消'}
                      </button>
                      {!teacher ? (
                        <button className="btn primary" disabled={busy === 'save'} onClick={save}>
                          <Save size={15} /> {busy === 'save' ? '保存中…' : draft.id ? '保存 Agent 配置' : '创建 Agent'}
                        </button>
                      ) : (
                        <button className="btn primary" disabled={busy === 'save'} onClick={save}>
                          <Save size={15} /> {busy === 'save' ? '保存中…' : '保存名称与资料'}
                        </button>
                      )}
                    </div>
                  </>
                ) : (
                  <div className="empty-inline">选择左侧 Agent，或新建一个 Agent。</div>
                )}
              </section>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
