import { useEffect, useRef, useState } from 'react';
import { AnimatePresence, motion } from 'framer-motion';
import {
  AlertCircle,
  CalendarClock,
  CalendarDays,
  Check,
  FileSpreadsheet,
  Image as ImageIcon,
  Loader2,
  Plus,
  Sparkles,
  Trash2,
  Upload,
  Wand2,
  X,
} from 'lucide-react';
import { api, apiUpload } from './api';
import CalendarSettingsPanel from './CalendarSettingsPanel';
import type { TimetableDraft, TimetableEntry, TimetableImportResult, TimetableSettings } from './types';

const WEEKDAYS = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];

interface EntryForm {
  course_name: string;
  weekday: number;
  start_period: string;
  end_period: string;
  start_time: string;
  end_time: string;
  location: string;
  teacher: string;
  weeks: string;
}

const emptyEntry = (): EntryForm => ({
  course_name: '',
  weekday: 1,
  start_period: '1',
  end_period: '2',
  start_time: '',
  end_time: '',
  location: '',
  teacher: '',
  weeks: '1-16',
});

const SOURCE_LABEL: Record<string, string> = {
  text: '文本解析',
  model: '模型解析',
  excel: 'Excel 解析',
  'excel+model': 'Excel + 模型解析',
  vision: '视觉模型识别',
  ocr: '本地 OCR 识别',
  'ocr+model': 'OCR + 模型解析',
  image: '图片识别',
};

export default function TimetableModal({
  open,
  onClose,
  onToast,
  onChanged,
  activeTab,
}: {
  open: boolean;
  onClose: () => void;
  onToast: (message: string, error?: boolean) => void;
  onChanged?: () => void;
  activeTab?: 'table' | 'settings';
}) {
  const [entries, setEntries] = useState<TimetableEntry[]>([]);
  const [form, setForm] = useState<EntryForm>(emptyEntry());
  const [pasteText, setPasteText] = useState('');
  const [busy, setBusy] = useState('');
  const [importing, setImporting] = useState('');
  const [preview, setPreview] = useState<TimetableDraft[]>([]);
  const [previewMeta, setPreviewMeta] = useState<{
    source: string;
    warnings: string[];
    usedModel: boolean;
  } | null>(null);
  const [dragActive, setDragActive] = useState(false);
  const [tab, setTab] = useState<'table' | 'settings'>('table');
  const [settings, setSettings] = useState<TimetableSettings | null>(null);
  const [settingsLoading, setSettingsLoading] = useState(false);
  const fileRef = useRef<HTMLInputElement | null>(null);
  const panelRef = useRef<HTMLDivElement | null>(null);

  const load = async () => {
    try {
      const data = await api<{ entries: TimetableEntry[] }>('/timetable');
      setEntries(data.entries);
    } catch (err: any) {
      onToast(err.message || '加载课表失败', true);
    }
  };

  const switchTab = (next: 'table' | 'settings') => {
    setTab(next);
    window.requestAnimationFrame(() => panelRef.current?.scrollTo({ top: 0 }));
  };

  const loadSettings = async () => {
    setSettingsLoading(true);
    try {
      const data = await api<TimetableSettings>('/timetable/settings');
      setSettings(data);
    } catch (err: any) {
      onToast(err.message || '加载校历与作息设置失败', true);
    } finally {
      setSettingsLoading(false);
    }
  };

  useEffect(() => {
    if (open) {
      load();
      loadSettings();
      setTab(activeTab || 'table');
      setForm(emptyEntry());
      setPasteText('');
      setPreview([]);
      setPreviewMeta(null);
      setImporting('');
      setDragActive(false);
    }
  }, [open]);

  useEffect(() => {
    if (!open || !activeTab) return;
    setTab(activeTab);
    window.requestAnimationFrame(() => panelRef.current?.scrollTo({ top: 0 }));
  }, [activeTab, open]);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [open, onClose]);

  const applyImportResult = (result: TimetableImportResult, successLabel: string) => {
    setPreview(result.entries);
    setPreviewMeta({
      source: result.source,
      warnings: result.warnings || [],
      usedModel: result.used_model,
    });
    if (result.entries.length > 0) {
      onToast(`${successLabel}，识别到 ${result.count} 条课程安排，请确认后导入`);
    } else {
      const first = result.warnings?.[0] || '没有识别到课程安排';
      onToast(first, true);
    }
  };

  const parseText = async () => {
    if (!pasteText.trim()) {
      onToast('请先粘贴课表文字或表格内容', true);
      return;
    }
    setImporting('text');
    try {
      const result = await api<TimetableImportResult>('/timetable/parse', {
        method: 'POST',
        body: { text: pasteText },
      });
      applyImportResult(result, '文本解析完成');
    } catch (err: any) {
      onToast(err.message || '课表文本解析失败', true);
    } finally {
      setImporting('');
    }
  };

  const handleFile = async (file: File) => {
    if (!file) return;
    if (file.size > 10 * 1024 * 1024) {
      onToast('文件过大，请上传 10MB 以内的课表图片或表格', true);
      return;
    }
    const formData = new FormData();
    formData.append('file', file);
    setImporting('file');
    try {
      const result = await apiUpload<TimetableImportResult>('/timetable/import', formData);
      applyImportResult(result, `已解析「${file.name}」`);
    } catch (err: any) {
      onToast(err.message || '文件解析失败', true);
    } finally {
      setImporting('');
    }
  };

  const removePreview = (index: number) => {
    setPreview((prev) => prev.filter((_, idx) => idx !== index));
  };

  const confirmImport = async () => {
    if (preview.length === 0) return;
    setImporting('save');
    try {
      const result = await api<{ entries: TimetableEntry[]; count: number }>('/timetable/batch', {
        method: 'POST',
        body: { entries: preview },
      });
      setPreview([]);
      setPreviewMeta(null);
      setPasteText('');
      await load();
      onChanged?.();
      onToast(`已成功导入 ${result.count} 条课程安排`);
    } catch (err: any) {
      onToast(err.message || '导入失败，请检查课程信息', true);
    } finally {
      setImporting('');
    }
  };

  const add = async () => {
    if (!form.course_name.trim()) {
      onToast('请填写课程名称', true);
      return;
    }
    setBusy('add');
    try {
      await api('/timetable', {
        method: 'POST',
        body: {
          course_name: form.course_name.trim(),
          weekday: Number(form.weekday),
          start_period: form.start_period ? Number(form.start_period) : null,
          end_period: form.end_period ? Number(form.end_period) : null,
          start_time: form.start_time.trim(),
          end_time: form.end_time.trim(),
          location: form.location.trim(),
          teacher: form.teacher.trim(),
          weeks: form.weeks.trim(),
          note: '',
        },
      });
      setForm({ ...emptyEntry(), weekday: form.weekday, start_period: form.start_period, end_period: form.end_period });
      await load();
      onChanged?.();
      onToast('课程已添加到课表');
    } catch (err: any) {
      onToast(err.message || '添加失败', true);
    } finally {
      setBusy('');
    }
  };

  const remove = async (entry: TimetableEntry) => {
    if (!window.confirm(`确定删除「${entry.course_name}」吗？`)) return;
    setBusy('del-' + entry.id);
    try {
      await api(`/timetable/${entry.id}`, { method: 'DELETE' });
      await load();
      onChanged?.();
      onToast('已删除');
    } catch (err: any) {
      onToast(err.message || '删除失败', true);
    } finally {
      setBusy('');
    }
  };

  return (
    <AnimatePresence>
      {open && (
        <motion.div className="modal-backdrop" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} onClick={onClose}>
          <motion.div
            ref={panelRef}
            className="modal-panel wide tt-modal"
            initial={{ y: 24, opacity: 0, scale: 0.98 }}
            animate={{ y: 0, opacity: 1, scale: 1 }}
            exit={{ y: 16, opacity: 0, scale: 0.98 }}
            transition={{ type: 'spring', damping: 24, stiffness: 280 }}
            onClick={(event) => event.stopPropagation()}
          >
            <div className="modal-head">
              <div>
                <h2>我的课表</h2>
                <p className="modal-sub">导入课表，并设置校历与作息时间</p>
              </div>
              <button className="icon-btn" onClick={onClose} aria-label="关闭">
                <X size={18} />
              </button>
            </div>

            <div className="tt-tabs">
              <button className={'tt-tab' + (tab === 'table' ? ' active' : '')} onClick={() => switchTab('table')}>
                <CalendarClock size={15} /> 课程表
              </button>
              <button className={'tt-tab' + (tab === 'settings' ? ' active' : '')} onClick={() => switchTab('settings')}>
                <CalendarDays size={15} /> 校历与作息
                {settings && (!settings.term || !settings.bell) && <i className="dot warn" />}
              </button>
            </div>

            {tab === 'settings' ? (
              <div className="tt-settings-wrap">
                {settingsLoading && !settings ? (
                  <div className="empty-inline">正在加载校历与作息设置…</div>
                ) : settings ? (
                  <CalendarSettingsPanel
                    settings={settings}
                    onToast={onToast}
                    onSaved={(next) => setSettings(next)}
                  />
                ) : (
                  <div className="empty-inline">无法加载校历与作息设置，请关闭后重试。</div>
                )}
              </div>
            ) : (
              <>
                {settings && (
                  <div className={'tt-config-banner' + (!settings.term || !settings.bell ? ' warn' : ' ready')}>
                    {!settings.term || !settings.bell ? <AlertCircle size={17} /> : <Check size={17} />}
                    <div>
                      <strong>
                        {!settings.term && !settings.bell
                          ? '还没有设置校历与作息时间'
                          : !settings.term
                            ? '还没有设置校历（第一周开始日期）'
                            : !settings.bell
                              ? '还没有设置作息时间'
                              : `校历：${settings.term.name}${
                                  settings.week_phase === 'active'
                                    ? ` · 当前第 ${settings.current_week} 周`
                                    : settings.week_phase === 'before'
                                      ? ' · 尚未开学'
                                      : ' · 本学期已结束'
                                } · 作息：${settings.bell.name}（每天 ${settings.bell.periods_per_day} 节）`}
                      </strong>
                      <p>
                        {!settings.term && !settings.bell
                          ? '未设置时：课表查询无法按周次过滤（单双周/第几周），也无法补齐每节课的上下课时间。点右侧「去设置」填写第一周开始日期、每天节数、每节课时长、课间和午休。'
                          : !settings.term
                            ? '未设置校历：课表查询暂时无法按周次过滤（单双周/第几周）。点右侧「去设置」填写第一周开始日期和总周数。'
                            : !settings.bell
                              ? '未设置作息：课表查询暂时无法补齐每节课的具体上下课时间。点右侧「去设置」填写每天节数、每节课时长、课间和午休。'
                              : '课表查询会按当前周次过滤单双周，并自动补齐每节课的上下课时间；可在「校历与作息」中随时修改。'}
                      </p>
                    </div>
                    <button className="btn ghost sm" onClick={() => switchTab('settings')}>
                      {!settings.term || !settings.bell ? '去设置' : '修改'}
                    </button>
                  </div>
                )}

                <div className="timetable-layout">
              <section>
                <div className="section-label">
                  <Sparkles size={15} /> 智能导入课表
                  <em className="muted">（图片 / Excel / CSV / 文本，先识别预览再确认）</em>
                </div>

                <div
                  data-tour="timetable-import"
                  className={'import-drop' + (dragActive ? ' drag' : '') + (importing === 'file' ? ' busy' : '')}
                  onClick={() => fileRef.current?.click()}
                  onDragOver={(event) => {
                    event.preventDefault();
                    setDragActive(true);
                  }}
                  onDragLeave={() => setDragActive(false)}
                  onDrop={(event) => {
                    event.preventDefault();
                    setDragActive(false);
                    const file = event.dataTransfer.files?.[0];
                    if (file) handleFile(file);
                  }}
                >
                  <input
                    ref={fileRef}
                    type="file"
                    hidden
                    accept=".png,.jpg,.jpeg,.webp,.bmp,.gif,.xlsx,.xlsm,.csv,.tsv,.txt,.md,.json"
                    onChange={(event) => {
                      const file = event.target.files?.[0];
                      if (file) handleFile(file);
                      event.target.value = '';
                    }}
                  />
                  <div className="import-drop-icon">
                    {importing === 'file' ? <Loader2 size={22} className="spin" /> : <Upload size={22} />}
                  </div>
                  <div className="import-drop-text">
                    <strong>{importing === 'file' ? '正在识别课表…' : '点击上传，或把课表图片 / Excel 拖到这里'}</strong>
                    <span>
                      <ImageIcon size={12} /> PNG / JPG / WebP 课表图片（本地 OCR 识别，配置视觉模型后自动增强）
                      <FileSpreadsheet size={12} /> XLSX / CSV / TXT / JSON，最大 10MB
                    </span>
                  </div>
                </div>

                <div className="paste-import">
                  <textarea
                    className="bulk-input"
                    rows={3}
                    value={pasteText}
                    onChange={(event) => setPasteText(event.target.value)}
                    placeholder={
                      '或者直接粘贴课表文字 / 从教务系统复制的表格，例如：\n周一 1-2节 数据库原理 教A101 张老师 1-16周\n节次\t星期一\t星期二\n1-2节\t数据结构 教B203 李老师\t'
                    }
                  />
                  <button className="btn ghost" disabled={importing === 'text'} onClick={parseText}>
                    {importing === 'text' ? <Loader2 size={15} className="spin" /> : <Wand2 size={15} />}
                    {importing === 'text' ? '正在解析…' : '智能解析文字课表'}
                  </button>
                </div>

                <AnimatePresence initial={false}>
                  {(preview.length > 0 || (previewMeta && previewMeta.warnings.length > 0)) && previewMeta && (
                    <motion.div
                      className="import-preview"
                      initial={{ opacity: 0, height: 0, y: -6 }}
                      animate={{ opacity: 1, height: 'auto', y: 0 }}
                      exit={{ opacity: 0, height: 0, y: -6 }}
                    >
                      <div className="import-preview-head">
                        <div>
                          <strong>识别预览</strong>
                          <span className="mini-tag">{SOURCE_LABEL[previewMeta.source] || previewMeta.source}</span>
                          <span className="muted small">{preview.length} 条待导入</span>
                        </div>
                        {preview.length > 0 && (
                          <button
                            className="link-btn"
                            onClick={() => {
                              setPreview([]);
                              setPreviewMeta(null);
                            }}
                          >
                            清空
                          </button>
                        )}
                      </div>
                      {previewMeta.warnings.length > 0 && (
                        <div className="import-warnings">
                          {previewMeta.warnings.map((warning, index) => (
                            <p key={index}>
                              <AlertCircle size={13} /> {warning}
                            </p>
                          ))}
                        </div>
                      )}
                      {preview.length > 0 && (
                        <>
                          <div className="preview-list">
                            {preview.map((item, index) => (
                              <motion.div
                                key={`${item.course_name}-${item.weekday}-${item.start_period}-${index}`}
                                className="preview-item"
                                layout
                                initial={{ opacity: 0, y: 6 }}
                                animate={{ opacity: 1, y: 0 }}
                              >
                                <span className={'preview-day day-' + item.weekday}>{WEEKDAYS[item.weekday - 1]}</span>
                                <div className="preview-body">
                                  <strong>{item.course_name}</strong>
                                  <small>
                                    {[
                                      item.start_period
                                        ? `第${item.start_period}-${item.end_period ?? item.start_period}节`
                                        : '',
                                      item.start_time ? `${item.start_time}-${item.end_time}` : '',
                                      item.location,
                                      item.teacher,
                                      item.weeks ? `${item.weeks}周` : '',
                                    ]
                                      .filter(Boolean)
                                      .join(' · ') || '未识别到时间地点'}
                                  </small>
                                </div>
                                <button
                                  className="icon-btn tiny"
                                  onClick={() => removePreview(index)}
                                  aria-label="移除该条预览"
                                >
                                  <X size={14} />
                                </button>
                              </motion.div>
                            ))}
                          </div>
                          <div className="preview-actions">
                            <button className="btn primary sm" disabled={importing === 'save'} onClick={confirmImport}>
                              {importing === 'save' ? (
                                <Loader2 size={14} className="spin" />
                              ) : (
                                <Check size={14} />
                              )}
                              {importing === 'save' ? '正在导入…' : `确认导入 ${preview.length} 条课程安排`}
                            </button>
                            <span className="muted small">
                              识别结果有误？可删除错误条目，或改用右侧手动添加 / 换一张更清晰的图。
                            </span>
                          </div>
                        </>
                      )}
                    </motion.div>
                  )}
                </AnimatePresence>

                <div className="section-label spaced">
                  <Plus size={15} /> 手动添加一门课
                </div>
                <div className="form-grid two">
                  <label className="field">
                    <span>课程名称</span>
                    <input
                      value={form.course_name}
                      placeholder="例如：数据库原理"
                      onChange={(e) => setForm({ ...form, course_name: e.target.value })}
                    />
                  </label>
                  <label className="field">
                    <span>星期</span>
                    <select value={form.weekday} onChange={(e) => setForm({ ...form, weekday: Number(e.target.value) })}>
                      {WEEKDAYS.map((label, index) => (
                        <option key={label} value={index + 1}>
                          {label}
                        </option>
                      ))}
                    </select>
                  </label>
                </div>
                <div className="form-grid four">
                  <label className="field">
                    <span>开始节次</span>
                    <input
                      type="number"
                      min="1"
                      max="16"
                      value={form.start_period}
                      onChange={(e) => setForm({ ...form, start_period: e.target.value })}
                    />
                  </label>
                  <label className="field">
                    <span>结束节次</span>
                    <input
                      type="number"
                      min="1"
                      max="16"
                      value={form.end_period}
                      onChange={(e) => setForm({ ...form, end_period: e.target.value })}
                    />
                  </label>
                  <label className="field">
                    <span>开始时间</span>
                    <input
                      placeholder="08:00"
                      value={form.start_time}
                      onChange={(e) => setForm({ ...form, start_time: e.target.value })}
                    />
                  </label>
                  <label className="field">
                    <span>结束时间</span>
                    <input
                      placeholder="09:40"
                      value={form.end_time}
                      onChange={(e) => setForm({ ...form, end_time: e.target.value })}
                    />
                  </label>
                </div>
                <div className="form-grid three">
                  <label className="field">
                    <span>上课地点</span>
                    <input
                      placeholder="教A101"
                      value={form.location}
                      onChange={(e) => setForm({ ...form, location: e.target.value })}
                    />
                  </label>
                  <label className="field">
                    <span>任课教师</span>
                    <input
                      placeholder="张老师"
                      value={form.teacher}
                      onChange={(e) => setForm({ ...form, teacher: e.target.value })}
                    />
                  </label>
                  <label className="field">
                    <span>周次</span>
                    <input placeholder="1-16" value={form.weeks} onChange={(e) => setForm({ ...form, weeks: e.target.value })} />
                  </label>
                </div>
                <button className="btn primary" disabled={busy === 'add'} onClick={add}>
                  <Plus size={15} /> {busy === 'add' ? '添加中…' : '添加到课表'}
                </button>
              </section>

              <section>
                <div className="section-label">
                  <CalendarClock size={15} /> 已录入课程 <em className="muted">（{entries.length} 门）</em>
                </div>
                {entries.length === 0 ? (
                  <div className="empty-inline">课表还是空的，先在左侧上传课表图片或手动添加课程吧。</div>
                ) : (
                  <div className="tt-list">
                    {WEEKDAYS.map((label, index) => {
                      const dayEntries = entries.filter((item) => item.weekday === index + 1);
                      if (dayEntries.length === 0) return null;
                      return (
                        <div key={label} className="tt-day">
                          <div className="tt-day-title">{label}</div>
                          {dayEntries.map((entry) => (
                            <div key={entry.id} className="tt-item">
                              <div>
                                <strong>{entry.course_name}</strong>
                                <div className="tt-detail">
                                  {entry.start_period ? `第${entry.start_period}-${entry.end_period ?? entry.start_period}节` : ''}
                                  {entry.start_time ? ` ${entry.start_time}-${entry.end_time}` : ''}
                                  {entry.location ? ` · ${entry.location}` : ''}
                                  {entry.teacher ? ` · ${entry.teacher}` : ''}
                                  {entry.weeks ? ` · ${entry.weeks}周` : ''}
                                </div>
                              </div>
                              <button
                                className="icon-btn danger"
                                disabled={busy === 'del-' + entry.id}
                                onClick={() => remove(entry)}
                                aria-label="删除课程"
                              >
                                <Trash2 size={15} />
                              </button>
                            </div>
                          ))}
                        </div>
                      );
                    })}
                  </div>
                )}
              </section>
                </div>
              </>
            )}
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
