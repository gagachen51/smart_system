import { useEffect, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  BookOpen,
  CheckCircle2,
  ClipboardCheck,
  Loader2,
  RefreshCw,
  Sparkles,
  X,
  XCircle,
} from 'lucide-react';
import { api } from './api';

interface QuizCitation {
  course_name?: string;
  document_title?: string;
  snippet?: string;
}

interface QuizQuestion {
  question: string;
  options: string[];
  citation?: QuizCitation | null;
}

interface Quiz {
  id: number;
  title: string;
  topic?: string;
  created_at?: string;
  questions: QuizQuestion[];
}

interface QuizHistoryItem {
  id: number;
  title: string;
  topic: string;
  created_at: string;
  attempts: number;
  best_score: number | null;
  last_score: number | null;
  last_total: number | null;
  question_count: number;
  questions: QuizQuestion[];
}

interface QuizResultItem {
  index: number;
  selected: number | null;
  correct: boolean;
  answer_index: number;
  explanation: string;
  citation?: QuizCitation | null;
}

interface QuizSubmitResult {
  quiz_id: number;
  score: number;
  total: number;
  results: QuizResultItem[];
}

interface WrongItem {
  quiz_id: number;
  quiz_title: string;
  created_at: string;
  question: string;
  options: string[];
  answer_index: number;
  explanation: string;
  citation?: QuizCitation | null;
  selected: number | null;
}

const OPTION_LETTERS = ['A', 'B', 'C', 'D', 'E'];

export default function QuizModal({
  open,
  onClose,
  onToast,
  workspaceId,
  workspaceName,
  hasCourses,
}: {
  open: boolean;
  onClose: () => void;
  onToast: (message: string, error?: boolean) => void;
  workspaceId: number | null;
  workspaceName: string;
  hasCourses: boolean;
}) {
  const [tab, setTab] = useState<'quiz' | 'wrongs'>('quiz');
  const [topic, setTopic] = useState('');
  const [count, setCount] = useState(4);
  const [generating, setGenerating] = useState(false);
  const [quiz, setQuiz] = useState<Quiz | null>(null);
  const [answers, setAnswers] = useState<Record<number, number>>({});
  const [result, setResult] = useState<QuizSubmitResult | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [wrongs, setWrongs] = useState<WrongItem[]>([]);
  const [wrongsLoading, setWrongsLoading] = useState(false);
  const [history, setHistory] = useState<QuizHistoryItem[]>([]);

  const loadWrongs = async () => {
    setWrongsLoading(true);
    try {
      const suffix = workspaceId ? `?workspace_id=${workspaceId}` : '';
      const data = await api<{ wrongs: WrongItem[] }>(`/quizzes/wrongs${suffix}`);
      setWrongs(data.wrongs || []);
    } catch (err: any) {
      if (err?.status !== 401) onToast(err.message || '加载错题本失败', true);
    } finally {
      setWrongsLoading(false);
    }
  };

  const loadHistory = async () => {
    try {
      const suffix = workspaceId ? `?workspace_id=${workspaceId}` : '';
      const data = await api<{ quizzes: QuizHistoryItem[] }>(`/quizzes${suffix}`);
      setHistory(data.quizzes || []);
    } catch {
      setHistory([]);
    }
  };

  useEffect(() => {
    if (!open) return;
    setTab('quiz');
    setQuiz(null);
    setResult(null);
    setAnswers({});
    setTopic('');
    setGenerating(false);
    loadHistory();
    loadWrongs();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, workspaceId]);

  const generate = async (event: React.FormEvent) => {
    event.preventDefault();
    if (!workspaceId) {
      onToast('请先选择一个 Agent', true);
      return;
    }
    setGenerating(true);
    setResult(null);
    setAnswers({});
    try {
      const created = await api<Quiz>('/quizzes/generate', {
        method: 'POST',
        body: { workspace_id: workspaceId, topic: topic.trim(), count },
      });
      setQuiz(created);
      onToast(`已生成 ${created.questions.length} 道基于课程资料的自测题`);
      await loadHistory();
    } catch (err: any) {
      onToast(err.message || '生成自测题失败', true);
    } finally {
      setGenerating(false);
    }
  };

  const submit = async () => {
    if (!quiz) return;
    if (Object.keys(answers).length < quiz.questions.length) {
      onToast(`还有 ${quiz.questions.length - Object.keys(answers).length} 题未作答`, true);
      return;
    }
    setSubmitting(true);
    try {
      const payload = quiz.questions.map((_, index) => answers[index] ?? null);
      const data = await api<QuizSubmitResult>(`/quizzes/${quiz.id}/submit`, {
        method: 'POST',
        body: { answers: payload },
      });
      setResult(data);
      onToast(`已判分：${data.score} / ${data.total}`);
      await loadWrongs();
      await loadHistory();
    } catch (err: any) {
      onToast(err.message || '提交失败', true);
    } finally {
      setSubmitting(false);
    }
  };

  const redo = (item: QuizHistoryItem) => {
    setQuiz({ id: item.id, title: item.title, topic: item.topic, created_at: item.created_at, questions: item.questions });
    setAnswers({});
    setResult(null);
    setTab('quiz');
  };

  const resetQuiz = () => {
    setQuiz(null);
    setAnswers({});
    setResult(null);
    setTopic('');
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
            className="modal-panel wide quiz-modal"
            initial={{ y: 24, opacity: 0, scale: 0.98 }}
            animate={{ y: 0, opacity: 1, scale: 1 }}
            exit={{ y: 16, opacity: 0, scale: 0.98 }}
            transition={{ type: 'spring', damping: 24, stiffness: 280 }}
            onClick={(event) => event.stopPropagation()}
          >
            <div className="modal-head">
              <div>
                <h2>
                  <ClipboardCheck size={20} /> 课程自测
                </h2>
                <p className="modal-sub">
                  只基于当前 Agent 的课程资料出题，每题带出处；做错的题自动进错题本，这是通用对话没有的复习闭环。
                </p>
              </div>
              <button className="icon-btn" onClick={onClose} aria-label="关闭">
                <X size={18} />
              </button>
            </div>

            <div className="kind-tabs quiz-tabs">
              <button className={'kind-tab' + (tab === 'quiz' ? ' active' : '')} onClick={() => setTab('quiz')}>
                出题自测
              </button>
              <button className={'kind-tab' + (tab === 'wrongs' ? ' active' : '')} onClick={() => setTab('wrongs')}>
                错题本 <span className="count">{wrongs.length}</span>
              </button>
            </div>

            {tab === 'quiz' && !quiz && (
              <div className="quiz-prep">
                <div className="quiz-hero">
                  <div className="quiz-hero-icon">
                    <ClipboardCheck size={24} />
                  </div>
                  <div className="quiz-hero-text">
                    <h3>用课程资料测一测</h3>
                    <p>
                      当前 Agent：{workspaceName || '未选择'} · 题目只取自它的课程资料，做错自动进错题本
                    </p>
                  </div>
                  <div className="quiz-hero-badges">
                    <span><BookOpen size={12} /> 仅课程资料</span>
                    <span><CheckCircle2 size={12} /> 自动判分</span>
                    <span><RefreshCw size={12} /> 错题回顾</span>
                  </div>
                </div>

                {!hasCourses && (
                  <div className="platform-default-hint muted">
                    <BookOpen size={15} />
                    <div>
                      <strong>当前 Agent 还没有课程资料</strong>
                      <span>请先在 Agent 配置里勾选课程，或到「我的课表 / 我的课程库」导入资料后再生成自测。</span>
                    </div>
                  </div>
                )}

                <form className="quiz-form" onSubmit={generate}>
                  <div className="quiz-form-main">
                    <label className="field">
                      <span>出题主题（留空 = 整门课程重点）</span>
                      <input
                        value={topic}
                        maxLength={80}
                        placeholder="例如：B+ 树索引、第三章 需求分析…"
                        onChange={(event) => setTopic(event.target.value)}
                      />
                    </label>
                    <div className="quiz-topic-chips">
                      {['', '核心概念', '易错点', '重点章节'].map((item) => (
                        <button
                          key={item || 'all'}
                          type="button"
                          className={'quiz-topic-chip' + (topic === item ? ' active' : '')}
                          onClick={() => setTopic(item)}
                        >
                          {item || '整门课重点'}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="quiz-form-side">
                    <span className="quiz-side-label">题量</span>
                    <div className="quiz-count-pills" role="group" aria-label="题量">
                      {[3, 4, 5].map((value) => (
                        <button
                          key={value}
                          type="button"
                          className={'quiz-count-pill' + (count === value ? ' active' : '')}
                          onClick={() => setCount(value)}
                        >
                          {value} 题
                        </button>
                      ))}
                    </div>
                  </div>

                  <button
                    className="btn primary quiz-generate-btn"
                    type="submit"
                    disabled={generating || !workspaceId || !hasCourses}
                  >
                    {generating ? <Loader2 size={15} className="spin" /> : <Sparkles size={15} />}
                    {generating ? '正在检索资料并出题…' : '生成自测题'}
                  </button>
                  <p className="quiz-generate-hint">生成通常需要几秒；每道题都带可核对的课程资料出处。</p>
                </form>

                {history.length > 0 && (
                  <div className="quiz-history">
                    <div className="quiz-history-head">最近自测</div>
                    {history.slice(0, 5).map((item) => (
                      <div key={item.id} className="quiz-history-item">
                        <div>
                          <strong>{item.title}</strong>
                          <small>
                            {item.question_count} 题
                            {item.last_total != null
                              ? ` · 最近 ${item.last_score ?? 0}/${item.last_total}`
                              : ' · 未作答'}
                            {item.best_score != null ? ` · 最佳 ${item.best_score}` : ''}
                          </small>
                        </div>
                        <button className="btn ghost xs" onClick={() => redo(item)}>
                          <RefreshCw size={12} /> 重做
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {tab === 'quiz' && quiz && (
              <div className="quiz-body">
                <div className="quiz-title-row">
                  <div>
                    <h3>{quiz.title}</h3>
                    <p>
                      {quiz.questions.length} 道单选题 · 来自当前 Agent 的课程资料
                      {result ? ` · 得分 ${result.score}/${result.total}` : ''}
                    </p>
                  </div>
                  {result && (
                    <button className="btn ghost sm" onClick={resetQuiz}>
                      <RefreshCw size={13} /> 再来一套
                    </button>
                  )}
                </div>

                {result && (
                  <div className={'quiz-score ' + (result.score === result.total ? 'perfect' : result.score * 2 >= result.total ? 'good' : 'weak')}>
                    <strong>
                      {result.score} / {result.total}
                    </strong>
                    <span>
                      {result.score === result.total
                        ? '全部正确！这部分知识点掌握得很稳。'
                        : result.score * 2 >= result.total
                          ? '基本掌握，错题已收进错题本，建议对照出处复习。'
                          : '错得较多，建议先看下面的解析和资料出处，再回对话里追问。'}
                    </span>
                  </div>
                )}

                <div className="quiz-questions">
                  {quiz.questions.map((item, index) => {
                    const outcome = result?.results[index];
                    return (
                      <div key={index} className={'quiz-question' + (outcome ? (outcome.correct ? ' is-correct' : ' is-wrong') : '')}>
                        <div className="quiz-q-head">
                          <span className="quiz-q-no">{index + 1}</span>
                          <strong>{item.question}</strong>
                        </div>
                        <div className="quiz-options">
                          {item.options.map((option, optionIndex) => {
                            let state = '';
                            if (result && outcome) {
                              if (optionIndex === outcome.answer_index) state = ' correct';
                              else if (optionIndex === outcome.selected) state = ' wrong';
                            } else if (answers[index] === optionIndex) {
                              state = ' selected';
                            }
                            return (
                              <button
                                key={optionIndex}
                                type="button"
                                disabled={Boolean(result)}
                                className={'quiz-option' + state}
                                onClick={() => setAnswers({ ...answers, [index]: optionIndex })}
                              >
                                <span className="quiz-option-letter">{OPTION_LETTERS[optionIndex] || optionIndex + 1}</span>
                                <span>{option}</span>
                                {result && outcome && optionIndex === outcome.answer_index && <CheckCircle2 size={16} />}
                                {result && outcome && optionIndex === outcome.selected && optionIndex !== outcome.answer_index && <XCircle size={16} />}
                              </button>
                            );
                          })}
                        </div>
                        {result && outcome && (
                          <div className="quiz-explain">
                            <p>
                              <strong>{outcome.correct ? '答对了' : '答案解析'}：</strong>
                              {outcome.explanation || '本题未提供解析。'}
                            </p>
                            {outcome.citation?.document_title && (
                              <div className="quiz-citation">
                                <BookOpen size={13} />
                                <span>
                                  出处：{outcome.citation.course_name ? `${outcome.citation.course_name} · ` : ''}
                                  {outcome.citation.document_title}
                                </span>
                                {outcome.citation.snippet && <em>“{outcome.citation.snippet}”</em>}
                              </div>
                            )}
                          </div>
                        )}
                        {!result && item.citation?.document_title && (
                          <div className="quiz-q-source">
                            <BookOpen size={12} /> 依据：{item.citation.course_name ? `${item.citation.course_name} · ` : ''}
                            {item.citation.document_title}
                          </div>
                        )}
                      </div>
                    );
                  })}
                </div>

                {!result && (
                  <div className="quiz-submit-row">
                    <span>
                      已作答 {Object.keys(answers).length} / {quiz.questions.length}
                    </span>
                    <button className="btn primary" onClick={() => void submit()} disabled={submitting}>
                      {submitting ? <Loader2 size={15} className="spin" /> : <CheckCircle2 size={15} />}
                      {submitting ? '判分中…' : '提交并查看解析'}
                    </button>
                  </div>
                )}
              </div>
            )}

            {tab === 'wrongs' && (
              <div className="quiz-body quiz-wrongs">
                {wrongsLoading && wrongs.length === 0 ? (
                  <div className="empty-inline">正在加载错题本…</div>
                ) : wrongs.length === 0 ? (
                  <div className="empty-inline">错题本还是空的。先做一套自测，答错的题会自动收集到这里。</div>
                ) : (
                  wrongs.map((item, index) => (
                    <div key={index} className="quiz-wrong-card">
                      <div className="quiz-wrong-head">
                        <span className="quiz-q-no">{index + 1}</span>
                        <strong>{item.question}</strong>
                      </div>
                      <div className="quiz-wrong-answer">
                        <span className="wrong-pick">
                          你的选择：{item.selected != null ? `${OPTION_LETTERS[item.selected]}. ${item.options[item.selected] ?? ''}` : '未作答'}
                        </span>
                        <span className="right-pick">
                          正确答案：{OPTION_LETTERS[item.answer_index]}. {item.options[item.answer_index] ?? ''}
                        </span>
                      </div>
                      {item.explanation && <p className="quiz-wrong-explain">{item.explanation}</p>}
                      {item.citation?.document_title && (
                        <div className="quiz-citation">
                          <BookOpen size={13} />
                          <span>
                            出处：{item.citation.course_name ? `${item.citation.course_name} · ` : ''}
                            {item.citation.document_title}
                          </span>
                        </div>
                      )}
                    </div>
                  ))
                )}
              </div>
            )}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
