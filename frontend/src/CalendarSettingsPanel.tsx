import { useMemo, useState } from 'react';
import { motion } from 'framer-motion';
import { AlertCircle, CalendarDays, Check, Clock, Loader2, Save, Sun } from 'lucide-react';
import { api } from './api';
import type { BellPeriod, TimetableSettings } from './types';

const WEEKDAYS = ['周一', '周二', '周三', '周四', '周五', '周六', '周日'];

interface FormState {
  term_name: string;
  start_date: string;
  total_weeks: number;
  week_offset: number;
  bell_name: string;
  day_start: string;
  class_minutes: number;
  break_minutes: number;
  lunch_after_period: number;
  lunch_minutes: number;
  periods_per_day: number;
}

function fromSettings(settings: TimetableSettings): FormState {
  const term = settings.term;
  const bell = settings.bell || settings.defaults.bell;
  return {
    term_name: term?.name || settings.defaults.term.name,
    start_date: term?.start_date || '',
    total_weeks: term?.total_weeks ?? settings.defaults.term.total_weeks,
    week_offset: term?.week_offset ?? settings.defaults.term.week_offset,
    bell_name: bell.name || '默认作息',
    day_start: bell.day_start || '08:00',
    class_minutes: bell.class_minutes,
    break_minutes: bell.break_minutes,
    lunch_after_period: bell.lunch_after_period,
    lunch_minutes: bell.lunch_minutes,
    periods_per_day: bell.periods_per_day,
  };
}

function parseTime(value: string): number | null {
  const match = /^(\d{1,2}):(\d{2})$/.exec(value || '');
  if (!match) return null;
  const hour = Number(match[1]);
  const minute = Number(match[2]);
  if (hour > 23 || minute > 59) return null;
  return hour * 60 + minute;
}

function formatTime(minutes: number): string {
  return `${String(Math.floor(minutes / 60)).padStart(2, '0')}:${String(minutes % 60).padStart(2, '0')}`;
}

function buildPeriods(form: FormState): {
  periods: BellPeriod[];
  error: string;
  lunch: { after: number; start: string; end: string; minutes: number } | null;
} {
  const startMinutes = parseTime(form.day_start);
  if (startMinutes === null) {
    return { periods: [], error: '第一节课时间格式应为 HH:MM', lunch: null };
  }
  const periodsCount = Number(form.periods_per_day);
  const classMinutes = Number(form.class_minutes);
  const breakMinutes = Number(form.break_minutes);
  const lunchAfter = Math.min(Number(form.lunch_after_period), periodsCount - 1);
  const lunchMinutes = Number(form.lunch_minutes);
  if (periodsCount < 1 || periodsCount > 16) {
    return { periods: [], error: '每天节数需在 1-16 之间', lunch: null };
  }
  if (classMinutes < 25 || classMinutes > 180) {
    return { periods: [], error: '每节课时长需在 25-180 分钟之间', lunch: null };
  }
  if (breakMinutes < 0 || breakMinutes > 60) {
    return { periods: [], error: '课间休息需在 0-60 分钟之间', lunch: null };
  }
  if (lunchMinutes < 0 || lunchMinutes > 300) {
    return { periods: [], error: '午休时长需在 0-300 分钟之间', lunch: null };
  }
  const periods: BellPeriod[] = [];
  let cursor = startMinutes;
  let lunch: { after: number; start: string; end: string; minutes: number } | null = null;
  for (let period = 1; period <= periodsCount; period += 1) {
    const end = cursor + classMinutes;
    if (end >= 24 * 60) {
      return { periods: [], error: '作息时间超过当天 24:00，请提前第一节课时间或减少每天节数', lunch: null };
    }
    periods.push({ period, start: formatTime(cursor), end: formatTime(end) });
    if (period === periodsCount) break;
    if (lunchAfter > 0 && period === lunchAfter) {
      const next = end + lunchMinutes;
      if (lunchMinutes > 0) {
        lunch = { after: period, start: formatTime(end), end: formatTime(next), minutes: lunchMinutes };
      }
      cursor = next;
    } else {
      cursor = end + breakMinutes;
    }
  }
  return { periods, error: '', lunch };
}

function weekdayOf(dateText: string): string {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(dateText)) return '';
  const parsed = new Date(dateText + 'T00:00:00');
  if (Number.isNaN(parsed.getTime())) return '';
  return WEEKDAYS[(parsed.getDay() + 6) % 7];
}

function weekRangeText(settings: TimetableSettings): string {
  if (!settings.term || settings.current_week === null) return '';
  const start = new Date(settings.term.start_date + 'T00:00:00');
  if (Number.isNaN(start.getTime())) return '';
  const weekStart = new Date(start.getTime() + (settings.current_week - 1) * 7 * 86400000);
  const weekEnd = new Date(weekStart.getTime() + 6 * 86400000);
  const fmt = (value: Date) => `${value.getMonth() + 1}月${value.getDate()}日`;
  return `${fmt(weekStart)} – ${fmt(weekEnd)}`;
}

export default function CalendarSettingsPanel({
  settings,
  onToast,
  onSaved,
}: {
  settings: TimetableSettings;
  onToast: (message: string, error?: boolean) => void;
  onSaved: (settings: TimetableSettings) => void;
}) {
  const [form, setForm] = useState<FormState>(() => fromSettings(settings));
  const [busy, setBusy] = useState('');
  const preview = useMemo(() => buildPeriods(form), [form]);

  const update = (patch: Partial<FormState>) => {
    setForm((prev) => {
      const next = { ...prev, ...patch };
      if (next.lunch_after_period >= next.periods_per_day) {
        next.lunch_after_period = Math.max(0, next.periods_per_day - 1);
      }
      return next;
    });
  };

  const saveTerm = async () => {
    if (!form.start_date) {
      onToast('请选择第一周开始日期（通常是本学期第一周的周一）', true);
      return;
    }
    setBusy('term');
    try {
      const data = await api<TimetableSettings>('/timetable/settings', {
        method: 'PUT',
        body: {
          term: {
            name: form.term_name.trim() || '本学期',
            start_date: form.start_date,
            total_weeks: Number(form.total_weeks),
            week_offset: Number(form.week_offset),
          },
        },
      });
      onSaved(data);
      onToast('校历已保存，课表查询会按当前周次筛选');
    } catch (err: any) {
      onToast(err.message || '保存校历失败', true);
    } finally {
      setBusy('');
    }
  };

  const saveBell = async () => {
    if (preview.error) {
      onToast(preview.error, true);
      return;
    }
    setBusy('bell');
    try {
      const data = await api<TimetableSettings>('/timetable/settings', {
        method: 'PUT',
        body: {
          bell: {
            name: form.bell_name.trim() || '默认作息',
            day_start: form.day_start,
            class_minutes: Number(form.class_minutes),
            break_minutes: Number(form.break_minutes),
            lunch_after_period: Number(form.lunch_after_period),
            lunch_minutes: Number(form.lunch_minutes),
            periods_per_day: Number(form.periods_per_day),
          },
        },
      });
      onSaved(data);
      onToast('作息时间已保存，课表查询会自动补齐上下课时间');
    } catch (err: any) {
      onToast(err.message || '保存作息时间失败', true);
    } finally {
      setBusy('');
    }
  };

  const term = settings.term;
  const bell = settings.bell;
  const selectedWeekday = weekdayOf(form.start_date);

  return (
    <div className="calendar-panel" data-tour="calendar-settings">
      <div className="calendar-status">
        <div className="calendar-status-card">
          <div className="calendar-status-icon">
            <CalendarDays size={18} />
          </div>
          <div>
            <span>当前教学周</span>
            {settings.week_phase === 'active' && term ? (
              <strong>
                第 {settings.current_week} 周
                <small>{term.name} · {weekRangeText(settings)}</small>
              </strong>
            ) : settings.week_phase === 'before' && term ? (
              <strong>
                尚未开学
                <small>第 1 周从 {term.start_date} 开始</small>
              </strong>
            ) : settings.week_phase === 'ended' && term ? (
              <strong>
                本学期已结束
                <small>{term.name} · 共 {term.total_weeks} 周</small>
              </strong>
            ) : (
              <strong>
                尚未设置校历
                <small>填写第一周开始日期后即可按周次筛选课表</small>
              </strong>
            )}
          </div>
        </div>
        <div className="calendar-status-card">
          <div className="calendar-status-icon soft">
            <Clock size={18} />
          </div>
          <div>
            <span>当前作息</span>
            {bell ? (
              <strong>
                {bell.name} · 每天 {bell.periods_per_day} 节
                <small>
                  {bell.day_start} 开始，第 {bell.periods_per_day} 节 {bell.periods[bell.periods.length - 1]?.end} 结束
                  {bell.lunch_after_period > 0 ? ` · 第 ${bell.lunch_after_period} 节后午休 ${bell.lunch_minutes} 分钟` : ' · 不设午休'}
                </small>
              </strong>
            ) : (
              <strong>
                尚未设置作息
                <small>设置每节课时长、课间和午休后自动生成时间表</small>
              </strong>
            )}
          </div>
        </div>
      </div>

      <div className="calendar-grid">
        <section className="calendar-card">
          <div className="calendar-card-head">
            <div>
              <h3>
                <CalendarDays size={16} /> 校历（学期与周次）
              </h3>
              <p>告诉系统哪一天是第 1 周的开始，之后「第几周」「单双周」「1-16 周」才能准确过滤。</p>
            </div>
          </div>
          <div className="form-grid two">
            <label className="field">
              <span>学期名称</span>
              <input
                value={form.term_name}
                maxLength={40}
                placeholder="例如：2026-2027 秋季学期"
                onChange={(event) => update({ term_name: event.target.value })}
              />
            </label>
            <label className="field">
              <span>第一周开始日期 *</span>
              <input
                type="date"
                value={form.start_date}
                onChange={(event) => update({ start_date: event.target.value })}
              />
            </label>
          </div>
          <div className="form-grid two">
            <label className="field">
              <span>学期总周数</span>
              <input
                type="number"
                min={1}
                max={30}
                value={form.total_weeks}
                onChange={(event) => update({ total_weeks: Number(event.target.value) || 1 })}
              />
            </label>
            <label className="field">
              <span>周次校准偏移</span>
              <input
                type="number"
                min={-10}
                max={10}
                value={form.week_offset}
                onChange={(event) => update({ week_offset: Number(event.target.value) || 0 })}
              />
            </label>
          </div>
          <div className="calendar-hint-row">
            <span className="muted small">
              {form.start_date
                ? `已选 ${form.start_date}（${selectedWeekday || '—'}）。第 1 周为 ${form.start_date} 起 7 天，之后每 7 天 +1 周。`
                : '不确定时请查学校校历：填「第一教学周」的周一日期，不是报到日或开学典礼日。'}
            </span>
          </div>
          <div className="calendar-hint-row">
            <span className="muted small">
              周次校准：如果系统算出的周次和实际差一周，可在这里加减偏移（例如填 +1 表示整体后移一周）。
            </span>
          </div>
          <div className="calendar-card-foot">
            <button className="btn primary" disabled={busy === 'term'} onClick={saveTerm}>
              {busy === 'term' ? <Loader2 size={15} className="spin" /> : <Save size={15} />}
              {busy === 'term' ? '保存中…' : '保存校历'}
            </button>
          </div>
        </section>

        <section className="calendar-card">
          <div className="calendar-card-head">
            <div>
              <h3>
                <Clock size={16} /> 作息时间（每天节数与上下课时间）
              </h3>
              <p>设置每天几节课、每节多久、课间和午休，系统自动生成每一节的上下课时间，课表查询会直接带出具体时间。</p>
            </div>
          </div>
          <div className="form-grid three">
            <label className="field">
              <span>作息名称</span>
              <input
                value={form.bell_name}
                maxLength={40}
                placeholder="例如：夏季作息 / 默认作息"
                onChange={(event) => update({ bell_name: event.target.value })}
              />
            </label>
            <label className="field">
              <span>每天节数</span>
              <input
                type="number"
                min={1}
                max={16}
                value={form.periods_per_day}
                onChange={(event) => update({ periods_per_day: Number(event.target.value) || 1 })}
              />
            </label>
            <label className="field">
              <span>第一节课时间</span>
              <input
                type="time"
                value={form.day_start}
                onChange={(event) => update({ day_start: event.target.value })}
              />
            </label>
          </div>
          <div className="form-grid three">
            <label className="field">
              <span>每节课时长（分钟）</span>
              <input
                type="number"
                min={25}
                max={180}
                value={form.class_minutes}
                onChange={(event) => update({ class_minutes: Number(event.target.value) || 45 })}
              />
            </label>
            <label className="field">
              <span>课间休息（分钟）</span>
              <input
                type="number"
                min={0}
                max={60}
                value={form.break_minutes}
                onChange={(event) => update({ break_minutes: Number(event.target.value) || 0 })}
              />
            </label>
            <label className="field">
              <span>午休时长（分钟）</span>
              <input
                type="number"
                min={0}
                max={300}
                value={form.lunch_minutes}
                onChange={(event) => update({ lunch_minutes: Number(event.target.value) || 0 })}
              />
            </label>
          </div>
          <label className="field">
            <span>午休安排在第几节后</span>
            <select
              value={form.lunch_after_period}
              onChange={(event) => update({ lunch_after_period: Number(event.target.value) })}
            >
              <option value={0}>不设午休</option>
              {Array.from({ length: Math.max(0, form.periods_per_day - 1) }, (_, index) => index + 1).map((value) => (
                <option key={value} value={value}>
                  第 {value} 节后午休（{form.lunch_minutes} 分钟）
                </option>
              ))}
            </select>
          </label>

          {preview.error ? (
            <div className="calendar-preview-error">
              <AlertCircle size={14} /> {preview.error}
            </div>
          ) : (
            <div className="bell-preview">
              <div className="bell-preview-head">
                <span>
                  <Sun size={14} /> 作息预览
                </span>
                <small className="muted">
                  第 1 节 {preview.periods[0]?.start} 开始 · 第 {preview.periods.length} 节 {preview.periods[preview.periods.length - 1]?.end} 结束
                </small>
              </div>
              <div className="bell-preview-grid">
                {preview.periods.map((period) => (
                  <div key={period.period} className="bell-period">
                    <span className="bell-period-no">第 {period.period} 节</span>
                    <span className="bell-period-time">
                      {period.start} - {period.end}
                    </span>
                  </div>
                ))}
              </div>
              {preview.lunch && (
                <motion.div className="bell-lunch" layout initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
                  <Clock size={14} />
                  <strong>午休</strong>
                  <span>
                    {preview.lunch.start} - {preview.lunch.end}（{preview.lunch.minutes} 分钟，第 {preview.lunch.after} 节后）
                  </span>
                </motion.div>
              )}
            </div>
          )}

          <div className="calendar-card-foot">
            <button className="btn primary" disabled={busy === 'bell' || Boolean(preview.error)} onClick={saveBell}>
              {busy === 'bell' ? <Loader2 size={15} className="spin" /> : <Check size={15} />}
              {busy === 'bell' ? '保存中…' : '保存作息设置'}
            </button>
          </div>
        </section>
      </div>
    </div>
  );
}
