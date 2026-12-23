"""Timetable intent detection, week-aware filtering and answer formatting."""

from __future__ import annotations

import re
from datetime import timedelta
from typing import Any

from .academic import (
    WEEKDAY_NAMES,
    is_schedule_info_question,
    resolve_entry_times,
    week_matches,
)

_TIME_WORDS = re.compile(
    r"(今天|明天|后天|大后天|下周[一二三四五六日天]?|这周[一二三四五六日天]?|本周[一二三四五六日天]?|周[一二三四五六日天]|星期[一二三四五六日天])"
)
_SCHEDULE_WORDS = re.compile(
    r"(课表|课程表|有什么课|上什么课|几点的课|几点上课|几点下课|几点放学|在哪上课|上课地点|上课时间|下课时间"
    r"|第几周|第几教学周|什么时候开学|开学日期|开学第一周|校历|作息|时间表|午休|课间休息|一节课|一天.{0,4}几节|每天.{0,4}几节)"
)


def is_timetable_question(question: str) -> bool:
    text = question or ""
    if is_schedule_info_question(text):
        return True
    if _SCHEDULE_WORDS.search(text):
        return True
    if _TIME_WORDS.search(text) and re.search(r"(课|上课|教室|老师|几点|日程|安排)", text):
        return True
    return False


def filter_day_entries(
    entries: list[dict[str, Any]],
    *,
    weekday: int,
    question: str,
    week_no: int | None,
    max_week: int = 30,
) -> list[dict[str, Any]]:
    day_entries = [entry for entry in entries if int(entry.get("weekday") or 0) == int(weekday)]
    if week_no is not None:
        day_entries = [
            entry
            for entry in day_entries
            if week_matches(entry.get("weeks") or "", int(week_no), max_week=max_week)
        ]
    text = question or ""
    matched = []
    for entry in day_entries:
        name = str(entry.get("course_name") or "")
        if name and (name in text or (len(name) >= 2 and name[:2] in text)):
            matched.append(entry)
    return matched or day_entries


def _entry_parts(entry: dict[str, Any], bell: dict[str, Any] | None) -> list[str]:
    parts: list[str] = []
    start, end = resolve_entry_times(entry, bell)
    start_period = entry.get("start_period")
    end_period = entry.get("end_period") or start_period
    if start and end:
        parts.append(f"{start}-{end}")
    elif start:
        parts.append(start)
    if start_period:
        if end_period and int(end_period) != int(start_period):
            parts.append(f"第{int(start_period)}-{int(end_period)}节")
        else:
            parts.append(f"第{int(start_period)}节")
    if entry.get("location"):
        parts.append(f"地点：{entry['location']}")
    if entry.get("teacher"):
        parts.append(f"教师：{entry['teacher']}")
    weeks = str(entry.get("weeks") or "").strip()
    if weeks:
        parts.append(f"周次：{weeks}")
    return parts


def _config_hints(
    entries: list[dict[str, Any]],
    *,
    term: dict[str, Any] | None,
    bell: dict[str, Any] | None,
) -> list[str]:
    hints: list[str] = []
    if term is None:
        hints.append(
            "尚未设置校历（第一周开始日期），本次未按周次过滤；到「我的课表 → 校历与作息」设置后可精确匹配当前周次。"
        )
    if bell is None and entries:
        if any(entry.get("start_period") and not entry.get("start_time") for entry in entries):
            hints.append(
                "尚未设置作息时间，无法补齐具体上下课时间；到「我的课表 → 校历与作息」配置每节课时长、课间和午休。"
            )
    return hints


def format_timetable_answer(
    entries: list[dict[str, Any]],
    target: dict[str, Any],
    *,
    term: dict[str, Any] | None,
    week_info: dict[str, Any],
    bell: dict[str, Any] | None,
) -> str:
    target_date = target["date"]
    weekday = int(target["weekday"])
    label = str(target.get("label") or "")
    prefix = f"{label}（{target_date.month}月{target_date.day}日 {WEEKDAY_NAMES[weekday]}"
    if term is not None:
        phase = week_info.get("phase")
        if phase == "before":
            return (
                f"{prefix}）还没有开学：{term['name']}第 1 周从 {week_info['start'].isoformat()} 开始"
                f"（共 {int(term['total_weeks'])} 周），这段时间没有课程安排。"
            )
        if phase == "ended":
            return (
                f"{prefix}）不在本学期教学周内：{term['name']}共 {int(term['total_weeks'])} 周，"
                f"第 1 周从 {week_info['start'].isoformat()} 开始，已于 {week_info['end'].isoformat()} 结束。"
            )
        if week_info.get("week"):
            prefix += f"，第 {week_info['week']} 周"
    prefix += "）"
    lines: list[str] = []
    if not entries:
        lines.append(f"你在{prefix}没有课程安排。")
    else:
        lines.append(f"你在{prefix}共有 {len(entries)} 门课：")
        lines.append("")
        for index, entry in enumerate(entries, start=1):
            parts = _entry_parts(entry, bell)
            suffix = f"（{'；'.join(parts)}）" if parts else ""
            lines.append(f"{index}. **{entry['course_name']}**{suffix}")
    hints = _config_hints(entries, term=term, bell=bell)
    if hints:
        lines.append("")
        lines.extend(f"> 提示：{hint}" for hint in hints)
    return "\n".join(lines).strip()


def format_week_answer(
    entries: list[dict[str, Any]],
    target: dict[str, Any],
    *,
    term: dict[str, Any] | None,
    week_info: dict[str, Any],
    bell: dict[str, Any] | None,
) -> str:
    start_date = target["date"]
    end_date = start_date + timedelta(days=6)
    range_text = f"{start_date.month}月{start_date.day}日 - {end_date.month}月{end_date.day}日"
    if term is not None:
        phase = week_info.get("phase")
        if phase == "before":
            return (
                f"{target.get('label', '本周')}（{start_date.isoformat()} ~ {end_date.isoformat()}）还没有开学："
                f"{term['name']}第 1 周从 {week_info['start'].isoformat()} 开始（共 {int(term['total_weeks'])} 周）。"
            )
        if phase == "ended":
            return (
                f"{target.get('label', '本周')}（{start_date.isoformat()} ~ {end_date.isoformat()}）不在本学期教学周内："
                f"{term['name']}共 {int(term['total_weeks'])} 周，已于 {week_info['end'].isoformat()} 结束。"
            )
        week_no = int(week_info["week"])
        header = f"第 {week_no} 周课程安排（{range_text}）："
        max_week = int(term["total_weeks"])
    else:
        week_no = None
        header = f"{target.get('label', '本周')}课程安排（{range_text}，未设置校历，未按周次过滤）："
        max_week = 30

    lines = [header, ""]
    visible_entries: list[dict[str, Any]] = []
    total = 0
    for weekday in range(1, 8):
        day_date = start_date + timedelta(days=weekday - 1)
        day_entries = [entry for entry in entries if int(entry.get("weekday") or 0) == weekday]
        if week_no is not None:
            day_entries = [
                entry
                for entry in day_entries
                if week_matches(entry.get("weeks") or "", week_no, max_week=max_week)
            ]
        if not day_entries:
            lines.append(f"- **{WEEKDAY_NAMES[weekday]}（{day_date.month}/{day_date.day}）**：无课")
            continue
        lines.append(f"- **{WEEKDAY_NAMES[weekday]}（{day_date.month}/{day_date.day}）**：")
        for entry in day_entries:
            total += 1
            visible_entries.append(entry)
            parts = _entry_parts(entry, bell)
            suffix = f"（{'；'.join(parts)}）" if parts else ""
            lines.append(f"  - **{entry['course_name']}**{suffix}")
    if total == 0:
        lines.append("")
        lines.append("这一周没有课程安排。")
    hints = _config_hints(visible_entries, term=term, bell=bell)
    if hints:
        lines.append("")
        lines.extend(f"> 提示：{hint}" for hint in hints)
    return "\n".join(lines).strip()


__all__ = [
    "filter_day_entries",
    "format_timetable_answer",
    "format_week_answer",
    "is_timetable_question",
]
