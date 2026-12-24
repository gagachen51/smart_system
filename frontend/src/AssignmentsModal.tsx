import { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  CheckCircle2,
  ClipboardList,
  Clock,
  Loader2,
  Send,
  Sparkles,
  X,
  XCircle,
} from 'lucide-react';
import { api } from './api';
import Markdown from './Markdown';
import type {
  AssignmentAgentQuery,
  AssignmentAskResult,
  AssignmentDetail,
  AssignmentListItem,
} from './types';

const OPTION_LABELS = ['A', 'B', 'C', 'D', 'E', 'F'];

interface AnswerDraft {
  selected: number | null;
  text: string;
}

function attemptLabel(attempt?: { status: string; score: number | null } | null): { text: string; tone: string } {
  if (!attempt) return { text: '未作答', tone: 'todo' };
  if (attempt.status === 'graded') return { text: `已批改 ${attempt.score ?? 0} 分`, tone: 'graded' };
  return { text: '已提交 · 待批改', tone: 'submitted' };
}

export default function AssignmentsModal({
  open,
  onClose,
  onToast,
  initialAssignmentId = null,
  onChanged,
}: {
  open: boolean;
  onClose: () => void;
  onToast: (message: string, error?: boolean) => void;
  initialAssignmentId?: number | null;
  onChanged?: () => void;
}) {
  const [list, setList] = useState<AssignmentListItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [detail, setDetail] = useState<AssignmentDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [answers, setAnswers] = useState<Record<number, AnswerDraft>>({});
  const [askText, setAskText] = useState('');
  const [askIndex, setAskIndex] = useState<string>('general');
  const [asking, setAsking] = useState(false);
  const [askLog, setAskLog] = useState<AssignmentAgentQuery[]>([]);
  const [submitting, setSubmitting] = useState(false);

  const applyDetail = (data: AssignmentDetail) => {
    setDetail(data);
    const attempt = data.my_attempt;
    const initial: Record<number, AnswerDraft> = {};
    (data.assignment.questions || []).forEach((question, index) => {
      let selectedOption: number | null = null;
      let text = '';
      if (attempt && data.role === 'student') {
        const stored = attempt.answers;
        const fromStored = stored && stored[index];
        if (fromStored) {
          selectedOption = typeof fromStored.selected === 'number' ? fromStored.selected : null;
          text = fromStored.text || '';
        } else if (attempt.status === 'graded') {
          const result = attempt.results.find((item) => item.index === index);
          if (result) {
            selectedOption = typeof result.selected === 'number' ? result.selected : null;
            text = result.text || '';
          }
        }
      }
      initial[index] = { selected: selectedOption, text };
    });
    setAnswers(initial);
    setAskLog(data.agent_queries || []);
    setAskText('');
    setAskIndex('general');
  };

  const loadDetail = async (assignmentId: number) => {
    setDetailLoading(true);
    try {
      const data = await api<AssignmentDetail>(`/assignments/${assignmentId}`);
      applyDetail(data);
    } catch (err: any) {
      setDetail(null);
      onToast(err.message || '加载作业失败', true);
    } finally {
      setDetailLoading(false);
    }
  };

  const loadList = async (preferId?: number | null) => {
    setLoading(true);
    try {
      const data = await api<{ assignments: AssignmentListItem[] }>('/assignments');
      setList(data.assignments || []);
      const wanted = preferId && data.assignments.some((item) => item.id === preferId)
        ? preferId
        : selectedId && data.assignments.some((item) => item.id === selectedId)
          ? selectedId
          : data.assignments[0]?.id ?? null;
      setSelectedId(wanted);
      if (wanted) await loadDetail(wanted);
      else setDetail(null);
    } catch (err: any) {
      onToast(err.message || '加载作业列表失败', true);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!open) return;
    setDetail(null);
    setSelectedId(null);
    loadList(initialAssignmentId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, initialAssignmentId]);

  const pickAssignment = async (assignmentId: number) => {
    if (assignmentId === selectedId) return;
    setSelectedId(assignmentId);
    setDetail(null);
    await loadDetail(assignmentId);
  };

  const setSingleAnswer = (questionIndex: number, optionIndex: number) => {
    setAnswers((prev) => ({
      ...prev,
      [questionIndex]: { selected: optionIndex, text: prev[questionIndex]?.text || '' },
    }));
  };

  const setShortAnswer = (questionIndex: number, text: string) => {
    setAnswers((prev) => ({
      ...prev,
      [questionIndex]: { selected: null, text },
    }));
  };

  const submit = async () => {
    if (!detail || detail.role !== 'student' || detail.my_attempt || submitting) return;
    const questions = detail.assignment.questions || [];
    const blanks = questions.filter((question, index) => {
      const draft = answers[index];
      if (question.type === 'short') return !(draft?.text || '').trim();
      return draft?.selected === null || draft?.selected === undefined;
    }).length;
    if (blanks > 0 && !window.confirm(`还有 ${blanks} 题未作答，确定直接提交吗？`)) return;
    setSubmitting(true);
    try {
      const payload = questions.map((question, index) => {
        const draft = answers[index];
        return question.type === 'short'
          ? { text: (draft?.text || '').trim() }
          : { selected: draft?.selected ?? null };
      });
      const result = await api<{ message: string; agent_queries: number }>(
        `/assignments/${detail.assignment.id}/submit`,
        { method: 'POST', body: { answers: payload } },
      );
      onToast(result.message || '作业已提交');
      await loadList(detail.assignment.id);
      onChanged?.();
    } catch (err: any) {
      onToast(err.message || '提交失败，请稍后重试', true);
    } finally {
      setSubmitting(false);
    }
  };

  const askAgent = async () => {
    if (!detail || detail.role !== 'student' || asking) return;
    if (detail.my_attempt) {
      onToast('已提交作业，不能再提交新的 Agent 提问', true);
      return;
    }
    const question = askText.trim();
    if (!question) {
      onToast('先写下你想问 Agent 的问题', true);
      return;
    }
    setAsking(true);
    try {
      const questionIndex = askIndex === 'general' ? null : Number(askIndex);
      const result = await api<AssignmentAskResult>(`/assignments/${detail.assignment.id}/ask`, {
        method: 'POST',
        body: { question, question_index: questionIndex },
      });
      setAskLog((prev) => [
        ...prev,
        {
          id: result.log_id,
          question_index: result.question_index,
          question,
          answer: result.answer,
          mode: result.mode,
          created_at: result.created_at,
        },
      ]);
      setAskText('');
    } catch (err: any) {
      onToast(err.message || '提问失败，请稍后重试', true);
    } finally {
      setAsking(false);
    }
  };

  const studentView = detail?.role === 'student' ? detail : null;
  const attempt = studentView?.my_attempt || null;
  const submitted = Boolean(attempt);
  const graded = attempt?.status === 'graded';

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
            className="modal-panel wide assignment-modal"
            initial={{ y: 24, opacity: 0, scale: 0.98 }}
            animate={{ y: 0, opacity: 1, scale: 1 }}
            exit={{ y: 16, opacity: 0, scale: 0.98 }}
            transition={{ type: 'spring', damping: 24, stiffness: 280 }}
            onClick={(event) => event.stopPropagation()}
          >
            <div className="modal-head">
              <div>
                <h2>
                  <ClipboardList size={20} /> 课程作业
                </h2>
                <p className="modal-sub">老师通过课程 Agent 发布的练习作业；不会的题可以边做边问 Agent，提问会记录为 Agent 使用情况</p>
              </div>
              <button className="icon-btn" onClick={onClose} aria-label="关闭">
                <X size={18} />
              </button>
            </div>

            <div className="assign-layout">
              <aside className="assign-side">
                <div className="teach-list-head">
                  <span>我的作业</span>
                  <em>{list.length}</em>
                </div>
                {loading && list.length === 0 ? (
                  <div className="empty-inline">加载中…</div>
                ) : list.length === 0 ? (
                  <div className="empty-inline small">
                    还没有收到作业。老师在课程 Agent 里发布作业后，会在这里和通知里提醒你。
                  </div>
                ) : (
                  <div className="assign-list">
                    {list.map((item) => {
                      const label = attemptLabel(item.attempt);
                      return (
                        <button
                          key={item.id}
                          className={'assign-card' + (item.id === selectedId ? ' active' : '')}
                          onClick={() => void pickAssignment(item.id)}
                        >
                          <strong>{item.title}</strong>
                          <small>
                            {item.course_name}
                            {item.teacher_name ? ` · ${item.teacher_name}` : ''}
                          </small>
                          <div className="assign-card-meta">
                            <span>{item.question_count} 题 · {item.total_points} 分</span>
                            <span className={'assign-pill ' + label.tone}>{label.text}</span>
                          </div>
                        </button>
                      );
                    })}
                  </div>
                )}
              </aside>

              <section className="assign-main">
                {detailLoading ? (
                  <div className="empty-inline">
                    <Loader2 size={15} className="spin" /> 正在加载作业…
                  </div>
                ) : !studentView ? (
                  <div className="adm-empty">
                    {loading ? '正在加载作业…' : '选择左侧的一门作业开始作答'}
                  </div>
                ) : (
                  <div className={'assign-content' + (submitted ? ' submitted' : '')}>
                    <div className="assign-detail">
                      <div className="assign-head">
                        <div>
                          <h3>{studentView.assignment.title}</h3>
                          <p>
                            {studentView.assignment.course_name}
                            {studentView.assignment.teacher_name
                              ? ` · ${studentView.assignment.teacher_name}`
                              : ''}
                            {' · '}满分 {studentView.assignment.total_points} 分
                          </p>
                        </div>
                        {attempt && (
                          <span className={'assign-pill ' + (graded ? 'graded' : 'submitted')}>
                            {graded ? (
                              <>
                                <CheckCircle2 size={12} /> 已批改 · {attempt.score} / {attempt.total} 分
                              </>
                            ) : (
                              <>
                                <Clock size={12} /> 已提交 · 待批改
                              </>
                            )}
                          </span>
                        )}
                      </div>

                      {studentView.assignment.instructions && (
                        <div className="assign-instructions">
                          <ClipboardList size={14} />
                          <span>{studentView.assignment.instructions}</span>
                        </div>
                      )}

                      {submitted && !graded && (
                        <div className="assign-banner pending">
                          <Clock size={15} />
                          <div>
                            <strong>作业已提交，等待老师批改</strong>
                            <span>
                              本次作答你向 Agent 提问 {attempt?.agent_queries ?? 0} 次，已记录为 Agent 使用情况；老师批改并生成讲解报告后，这里会展示得分、逐题解析与参考答案。
                            </span>
                          </div>
                        </div>
                      )}
                      {graded && attempt && (
                        <div className="assign-banner graded">
                          <CheckCircle2 size={15} />
                          <div>
                            <strong>
                              已批改：{attempt.score} / {attempt.total} 分
                              {attempt.objective_total ? `（客观题 ${attempt.objective_score} / ${attempt.objective_total}）` : ''}
                            </strong>
                            <span>
                              本次作答你向 Agent 提问 {attempt.agent_queries ?? 0} 次
                              {attempt.agent_used ? '（已记录为 Agent 使用情况）' : ''}。下方逐题展示对错、得分、解析与出处。
                            </span>
                          </div>
                        </div>
                      )}

                      <div className="assign-questions">
                        {(studentView.assignment.questions || []).map((question, index) => {
                          const draft = answers[index] || { selected: null, text: '' };
                          const result = graded ? attempt?.results.find((item) => item.index === index) : undefined;
                          const cardTone = result
                            ? result.type === 'single'
                              ? result.correct
                                ? ' correct'
                                : ' wrong'
                              : result.score >= result.points
                                ? ' correct'
                                : result.score > 0
                                  ? ' partial'
                                  : ' wrong'
                            : '';
                          return (
                            <div key={index} className={'assign-question' + cardTone}>
                              <div className="assign-q-head">
                                <span className="assign-q-no">第 {index + 1} 题</span>
                                <span className="assign-q-type">
                                  {question.type === 'short' ? '简答题' : '单项选择题'} · {question.points} 分
                                </span>
                                {result && (
                                  <span className={'assign-q-badge ' + cardTone.trim()}>
                                    {question.type === 'short'
                                      ? `得分 ${result.score} / ${result.points}`
                                      : result.correct
                                        ? '回答正确'
                                        : '回答错误'}
                                  </span>
                                )}
                              </div>
                              <p className="assign-q-stem">{question.stem}</p>

                              {question.type === 'single' ? (
                                <div className="assign-options">
                                  {(question.options || []).map((option, optionIndex) => {
                                    const chosen =
                                      result && question.type === 'single' && typeof result.selected === 'number'
                                        ? result.selected === optionIndex
                                        : draft.selected === optionIndex;
                                    const isCorrectOption =
                                      graded && result && result.answer_index === optionIndex;
                                    const isWrongChosen =
                                      graded && result && result.correct === false && chosen;
                                    const tone = isCorrectOption
                                      ? ' correct'
                                      : isWrongChosen
                                        ? ' wrong'
                                        : chosen
                                          ? ' selected'
                                          : '';
                                    return (
                                      <label key={optionIndex} className={'assign-option' + tone}>
                                        <input
                                          type="radio"
                                          name={`assignment-${studentView.assignment.id}-q-${index}`}
                                          checked={chosen}
                                          disabled={submitted}
                                          onChange={() => setSingleAnswer(index, optionIndex)}
                                        />
                                        <i>{OPTION_LABELS[optionIndex] || optionIndex + 1}</i>
                                        <span>{option}</span>
                                      </label>
                                    );
                                  })}
                                </div>
                              ) : (
                                <textarea
                                  className="assign-short"
                                  rows={3}
                                  disabled={submitted}
                                  value={draft.text}
                                  placeholder="写出你的思路与要点；不会的知识点可以在右侧问课程 Agent…"
                                  maxLength={2000}
                                  onChange={(event) => setShortAnswer(index, event.target.value)}
                                />
                              )}

                              {graded && result && (
                                <div className="assign-result">
                                  {question.type === 'short' && (
                                    <>
                                      {result.comment && (
                                        <p>
                                          <strong>老师评语</strong>：{result.comment}
                                        </p>
                                      )}
                                      {result.reference_answer && (
                                        <p>
                                          <strong>参考答案</strong>：{result.reference_answer}
                                        </p>
                                      )}
                                    </>
                                  )}
                                  {result.explanation && (
                                    <p>
                                      <strong>解析</strong>：{result.explanation}
                                    </p>
                                  )}
                                  {result.citation?.document_title && (
                                    <p className="assign-source">
                                      出处：《{result.citation.document_title}》
                                    </p>
                                  )}
                                  {question.type === 'single' && !result.correct && (
                                    <p className="assign-wrong-tip">
                                      <XCircle size={13} /> 你选择了{' '}
                                      {typeof result.selected === 'number'
                                        ? `${OPTION_LABELS[result.selected] || result.selected + 1}. ${
                                            (question.options || [])[result.selected] || ''
                                          }`
                                        : '未作答'}
                                      ，正确答案已用绿色标出。
                                    </p>
                                  )}
                                </div>
                              )}
                            </div>
                          );
                        })}
                      </div>

                      {!submitted && (
                        <div className="assign-submit-bar">
                          <span className="assign-submit-hint">
                            提交后客观题自动判分、简答题由老师 Agent 批改；老师生成讲解报告后可在本页查看逐题解析。
                          </span>
                          <button
                            className="btn primary"
                            onClick={() => void submit()}
                            disabled={submitting}
                          >
                            {submitting ? <Loader2 size={15} className="spin" /> : <Send size={15} />}
                            提交作业
                          </button>
                        </div>
                      )}
                    </div>

                    <aside className="assign-ask">
                      <div className="assign-ask-head">
                        <Sparkles size={15} />
                        <div>
                          <strong>不会？问课程 Agent</strong>
                          <span>
                            {submitted
                              ? '已提交，不能再新增提问'
                              : '查课程资料答疑；每次提问会记录在本次作业的 Agent 使用情况里'}
                          </span>
                        </div>
                      </div>

                      {!submitted ? (
                        <>
                          <label className="field">
                            <span>关联题目</span>
                            <select value={askIndex} onChange={(event) => setAskIndex(event.target.value)}>
                              <option value="general">通用提问（不指定题目）</option>
                              {studentView.assignment.questions.map((_, index) => (
                                <option key={index} value={String(index)}>
                                  第 {index + 1} 题
                                </option>
                              ))}
                            </select>
                          </label>
                          <textarea
                            className="assign-ask-input"
                            rows={2}
                            value={askText}
                            maxLength={500}
                            placeholder="例如：死锁的四个必要条件分别是什么意思？"
                            onChange={(event) => setAskText(event.target.value)}
                            onKeyDown={(event) => {
                              if (event.key === 'Enter' && !event.shiftKey && !(event.nativeEvent as any).isComposing) {
                                event.preventDefault();
                                void askAgent();
                              }
                            }}
                          />
                          <button
                            className="btn primary sm full"
                            onClick={() => void askAgent()}
                            disabled={asking}
                          >
                            {asking ? <Loader2 size={14} className="spin" /> : <Sparkles size={14} />}
                            {asking ? 'Agent 正在查资料…' : '问 Agent'}
                          </button>
                        </>
                      ) : (
                        <p className="assign-ask-note">
                          本次作业你已提问 {attempt?.agent_queries ?? 0} 次。下方保留提问记录，方便复习时回看。
                        </p>
                      )}

                      <div className="assign-ask-log">
                        {askLog.length === 0 && !submitted && (
                          <div className="assign-ask-empty">还没有提问记录。做不出来时在这里问，Agent 只依据本课程已发布资料回答。</div>
                        )}
                        {[...askLog].reverse().map((item) => (
                          <div key={item.id} className="assign-ask-item">
                            <div className="assign-ask-q">
                              <span>
                                {item.question_index !== null && item.question_index !== undefined
                                  ? `第 ${item.question_index + 1} 题`
                                  : '通用提问'}
                              </span>
                              {item.question}
                            </div>
                            <div className={'assign-ask-a' + (item.mode === 'refused' ? ' refused' : '')}>
                              {item.mode === 'refused' && <em>资料不足</em>}
                              <Markdown content={item.answer} />
                            </div>
                          </div>
                        ))}
                      </div>
                    </aside>
                  </div>
                )}
              </section>
            </div>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
