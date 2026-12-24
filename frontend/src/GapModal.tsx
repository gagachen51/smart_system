import { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import { Flag, Send, X } from 'lucide-react';
import { api } from './api';
import type { Course } from './types';

export default function GapModal({
  open,
  courses,
  question,
  onClose,
  onToast,
}: {
  open: boolean;
  courses: Course[];
  question: string;
  onClose: () => void;
  onToast: (message: string, error?: boolean) => void;
}) {
  const [courseId, setCourseId] = useState<number | ''>('');
  const [text, setText] = useState('');
  const [note, setNote] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!open) return;
    setCourseId(courses[0]?.id ?? '');
    setText(question);
    setNote('');
    setBusy(false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, question]);

  const submit = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!courseId) {
      onToast('请选择要反馈的课程', true);
      return;
    }
    if (!text.trim()) {
      onToast('请填写要反馈的问题', true);
      return;
    }
    setBusy(true);
    try {
      const data = await api<{ duplicate: boolean; course_name: string }>('/gaps', {
        method: 'POST',
        body: { course_id: Number(courseId), question: text.trim(), note: note.trim() },
      });
      onToast(
        data.duplicate
          ? `这个问题已经反馈过「${data.course_name}」的老师，补充后会解决`
          : `已反馈给「${data.course_name}」的老师，补充资料后就能回答你`,
      );
      onClose();
    } catch (err: any) {
      onToast(err.message || '反馈失败，请稍后重试', true);
    } finally {
      setBusy(false);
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
          <motion.form
            className="modal-panel gap-modal"
            onSubmit={submit}
            initial={{ y: 22, opacity: 0, scale: 0.98 }}
            animate={{ y: 0, opacity: 1, scale: 1 }}
            exit={{ y: 14, opacity: 0, scale: 0.98 }}
            transition={{ type: 'spring', damping: 24, stiffness: 280 }}
            onClick={(event) => event.stopPropagation()}
          >
            <div className="modal-head">
              <div>
                <h2>
                  <Flag size={19} /> 反馈资料缺口给老师
                </h2>
                <p className="modal-sub">
                  这个问题课程资料里暂时没有依据。反馈后老师会在「教师工作台」看到并补充资料，补充后再问就能答上来。
                </p>
              </div>
              <button type="button" className="icon-btn" onClick={onClose} aria-label="关闭">
                <X size={18} />
              </button>
            </div>

            {courses.length === 0 ? (
              <div className="empty-inline">
                当前 Agent 里没有老师 / 平台发布的官方课程，暂时无法反馈。<br />
                请先在「我的课程库」用老师给的邀请码加入课程。
              </div>
            ) : (
              <div className="gap-form">
                <label className="field">
                  <span>反馈给哪门课的老师</span>
                  <select value={courseId} onChange={(event) => setCourseId(Number(event.target.value))}>
                    {courses.map((course) => (
                      <option key={course.id} value={course.id}>
                        {course.name}（{course.code}）
                      </option>
                    ))}
                  </select>
                </label>
                <label className="field">
                  <span>没被覆盖的问题</span>
                  <textarea
                    rows={3}
                    maxLength={500}
                    value={text}
                    onChange={(event) => setText(event.target.value)}
                    placeholder="把你想问但资料里没有的内容写清楚"
                  />
                </label>
                <label className="field">
                  <span>补充说明（可选）</span>
                  <input
                    maxLength={300}
                    value={note}
                    onChange={(event) => setNote(event.target.value)}
                    placeholder="例如：第几章课件里没找到，或老师课上提过但没展开"
                  />
                </label>
                <div className="form-actions">
                  <button type="button" className="btn ghost" onClick={onClose}>
                    取消
                  </button>
                  <button className="btn primary" type="submit" disabled={busy}>
                    <Send size={14} /> {busy ? '提交中…' : '提交给老师'}
                  </button>
                </div>
              </div>
            )}
          </motion.form>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
