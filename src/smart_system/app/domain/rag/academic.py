"""Academic calendar, week expression parsing and bell-schedule helpers.

Design informed by mature open-source timetable projects:

* curriculum (MIT) — week expressions expanded per clause (odd/even weeks,
  ranges, exclusions);
* WakeUp Schedule / eastyou/timetable (MIT) — semester start date + current
  week, configurable section times, period -> start/end mapping;
* ClassIsland (GPL-3.0, ideas only) — time points distinguish classes, breaks
  and lunch separators.

All implementations here are original Python code written for this project.
"""

from __future__ import annotations

import re
import unicodedata
from datetime import date, datetime, timedelta
from typing import Any

WEEKDAY_NAMES = {1: "周一", 2: "周二", 3: "周三", 4: "周四", 5: "周五", 6: "周六", 7: "周日"}
WEEKDAY_CHARS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "日": 7, "天": 7}
_CN_DIGITS = {"零": 0, "一": 1, "二": 2, "两": 2, "三": 3, "四": 4, "五": 5, "六": 6, "七": 7, "八": 8, "九": 9}

_EXCLUSION_RE = re.compile(r"[（(](?:除|不含|去掉|排除)第?([\d,\-、\s]+?)周?[)）]")
_INTERVAL_RE = re.compile(r"[（(]?每\s*(\d+)\s*周[)）]?")
_ALL_WORDS = ("每周", "全周", "全学期", "整学期", "全部周", "所有周")

DEFAULT_BELL_CONFIG: dict[str, Any] = {
    "name": "默认作息",
    "day_start": "08:00",
    "class_minutes": 45,
    "break_minutes": 10,
    "lunch_after_period": 4,
    "lunch_minutes": 90,
    "periods_per_day": 12,
}


# ---------------------------------------------------------------------------
# Week expressions (1-16周, 1-8周(单), 9-16周(双), 1,3,5-7, 每周, ...)
# ---------------------------------------------------------------------------
def _normalize_dashes(value: Any) -> str:
    text = unicodedata.normalize("NFKC", str(value or ""))
    for dash in ("~", "～", "—", "–", "－", "至", "到"):
        text = text.replace(dash, "-")
    return text.strip()


def _parity_ok(week: int, odd: bool, even: bool) -> bool:
    if odd and even:
        return True
    if odd:
        return week % 2 == 1
    if even:
        return week % 2 == 0
    return True


def parse_week_expression(raw: Any, *, max_week: int = 30) -> frozenset[int]:
    """Expand a Chinese week expression into a set of week numbers.

    Empty / "每周" / unparseable values fall back to all weeks so a malformed
    expression never hides a course. Odd/even parity is applied per clause:
    ``1-8周(单),9-16周(双)`` -> 1,3,5,7,10,12,14,16.
    """

    total = frozenset(range(1, int(max_week) + 1))
    text = _normalize_dashes(raw)
    if not text or text.lower() == "all":
        return total
    if not re.search(r"\d", text) and any(word in text for word in _ALL_WORDS):
        return total

    excluded: set[int] = set()

    def _collect_excluded(match: re.Match[str]) -> str:
        for token in re.split(r"[,，、\s]+", match.group(1)):
            token = token.strip(" -")
            if not token:
                continue
            found = re.fullmatch(r"(\d{1,2})(?:-(\d{1,2}))?", token)
            if found:
                start = int(found.group(1))
                end = int(found.group(2) or start)
                if start > end:
                    start, end = end, start
                excluded.update(range(max(1, start), min(int(max_week), end) + 1))
        return " "

    text = _EXCLUSION_RE.sub(_collect_excluded, text)

    interval = 1

    def _collect_interval(match: re.Match[str]) -> str:
        nonlocal interval
        try:
            step = int(match.group(1))
        except ValueError:
            return " "
        if step > 1:
            interval = step
        return " "

    text = _INTERVAL_RE.sub(_collect_interval, text)

    weeks: set[int] = set()
    parsed_any = False
    for clause in re.split(r"[,，、;；]+", text):
        if not clause.strip():
            continue
        odd = "单" in clause
        even = "双" in clause
        cleaned = clause
        for token in ("单", "双", "周", "第", "星期", "礼拜", "(", ")", "（", "）", "[", "]", "{", "}", " "):
            cleaned = cleaned.replace(token, "")
        if not cleaned:
            if odd or even:
                selected = [
                    week
                    for week in range(1, int(max_week) + 1)
                    if _parity_ok(week, odd, even) and (interval <= 1 or (week - 1) % interval == 0)
                ]
                weeks.update(selected)
                parsed_any = True
            continue
        match = re.fullmatch(r"(\d{1,2})(?:-(\d{1,2}))?", cleaned)
        if not match:
            continue
        start = int(match.group(1))
        end = int(match.group(2) or start)
        if start > end:
            start, end = end, start
        values = list(range(max(1, start), min(int(max_week), end) + 1))
        if not values:
            continue
        base = values[0]
        selected = [
            week
            for week in values
            if _parity_ok(week, odd, even)
            and (interval <= 1 or (week - base) % interval == 0)
            and week not in excluded
        ]
        if selected:
            weeks.update(selected)
        parsed_any = True

    if not parsed_any and not weeks:
        return frozenset(week for week in total if week not in excluded)
    return frozenset(week for week in weeks if 1 <= week <= int(max_week) and week not in excluded)


def week_matches(week_expression: Any, week_no: int, *, max_week: int = 30) -> bool:
    return int(week_no) in parse_week_expression(week_expression, max_week=max_week)


def term_week_info(term: dict[str, Any] | None, target: date) -> dict[str, Any]:
    """Return teaching-week status for ``target`` relative to a term config."""

    if not term:
        return {"phase": "unconfigured", "week": None, "raw_week": None, "start": None, "end": None}
    start = date.fromisoformat(str(term["start_date"]))
    total = int(term.get("total_weeks") or 20)
    offset = int(term.get("week_offset") or 0)
    end = start + timedelta(days=total * 7 - 1)
    raw_week = (target - start).days // 7 + 1
    if raw_week < 1:
        return {"phase": "before", "week": None, "raw_week": raw_week, "start": start, "end": end}
    if raw_week > total:
        return {"phase": "ended", "week": None, "raw_week": raw_week, "start": start, "end": end}
    week = raw_week + offset
    if week < 1:
        return {"phase": "before", "week": None, "raw_week": raw_week, "start": start, "end": end}
    if week > total:
        return {"phase": "ended", "week": None, "raw_week": raw_week, "start": start, "end": end}
    return {"phase": "active", "week": week, "raw_week": raw_week, "start": start, "end": end}


def term_week_date_range(term: dict[str, Any], week_no: int) -> tuple[date, date]:
    start = date.fromisoformat(str(term["start_date"])) + timedelta(days=(int(week_no) - 1) * 7)
    return start, start + timedelta(days=6)


# ---------------------------------------------------------------------------
# Bell schedule (作息时间)
# ---------------------------------------------------------------------------
def parse_hhmm(value: Any) -> int:
    text = _normalize_dashes(value)
    match = re.fullmatch(r"(\d{1,2}):(\d{2})", text)
    if not match:
        raise ValueError("时间格式应为 HH:MM，例如 08:00")
    hour, minute = int(match.group(1)), int(match.group(2))
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        raise ValueError("时间超出范围（00:00–23:59）")
    return hour * 60 + minute


def format_hhmm(minutes: int) -> str:
    minutes = int(minutes)
    return f"{minutes // 60:02d}:{minutes % 60:02d}"


def generate_bell_periods(
    *,
    day_start: str,
    class_minutes: int,
    break_minutes: int,
    lunch_after_period: int,
    lunch_minutes: int,
    periods_per_day: int,
) -> list[dict[str, Any]]:
    """Generate per-period start/end times from school-bell parameters."""

    if not 1 <= int(periods_per_day) <= 16:
        raise ValueError("每天节数需在 1-16 之间")
    if not 25 <= int(class_minutes) <= 180:
        raise ValueError("每节课时长需在 25-180 分钟之间")
    if not 0 <= int(break_minutes) <= 60:
        raise ValueError("课间休息需在 0-60 分钟之间")
    if not 0 <= int(lunch_minutes) <= 300:
        raise ValueError("午休时长需在 0-300 分钟之间")
    if not 0 <= int(lunch_after_period) < int(periods_per_day):
        raise ValueError("午休位置需在 0（不设午休）到 每天节数-1 之间")
    start = parse_hhmm(day_start)
    periods: list[dict[str, Any]] = []
    for number in range(1, int(periods_per_day) + 1):
        end = start + int(class_minutes)
        if end >= 24 * 60:
            raise ValueError("作息时间超过当天 24:00，请提前第一节课时间或减少每天节数")
        periods.append({"period": number, "start": format_hhmm(start), "end": format_hhmm(end)})
        if number == int(periods_per_day):
            break
        if int(lunch_after_period) > 0 and number == int(lunch_after_period):
            start = end + int(lunch_minutes)
        else:
            start = end + int(break_minutes)
    return periods


def default_bell_settings() -> dict[str, Any]:
    config = dict(DEFAULT_BELL_CONFIG)
    config["periods"] = generate_bell_periods(
        day_start=config["day_start"],
        class_minutes=config["class_minutes"],
        break_minutes=config["break_minutes"],
        lunch_after_period=config["lunch_after_period"],
        lunch_minutes=config["lunch_minutes"],
        periods_per_day=config["periods_per_day"],
    )
    return config


def bell_lunch_info(bell: dict[str, Any] | None) -> dict[str, Any] | None:
    if not bell:
        return None
    periods = bell.get("periods") or []
    after = int(bell.get("lunch_after_period") or 0)
    minutes = int(bell.get("lunch_minutes") or 0)
    if after <= 0 or minutes <= 0 or after >= len(periods):
        return None
    return {
        "after_period": after,
        "start": periods[after - 1]["end"],
        "end": periods[after]["start"],
        "minutes": minutes,
    }


def resolve_entry_times(entry: dict[str, Any], bell: dict[str, Any] | None) -> tuple[str, str]:
    start = str(entry.get("start_time") or "").strip()
    end = str(entry.get("end_time") or "").strip()
    if bell:
        periods = bell.get("periods") or []
        by_number = {int(item["period"]): item for item in periods}
        start_period = entry.get("start_period")
        end_period = entry.get("end_period") or start_period
        if not start and start_period:
            start = str((by_number.get(int(start_period)) or {}).get("start") or "")
        if not end and end_period:
            end = str((by_number.get(int(end_period)) or {}).get("end") or "")
    return start, end


# ---------------------------------------------------------------------------
# Natural-language date resolution
# ---------------------------------------------------------------------------
def resolve_target(question: str, now: datetime) -> dict[str, Any]:
    """Resolve 今天/明天/周三/下周X/这周 into a concrete date and weekday."""

    text = str(question or "")
    today = now.date()
    today_weekday = today.isoweekday()
    monday = today - timedelta(days=today_weekday - 1)

    if "大后天" in text:
        target = today + timedelta(days=3)
        return {"date": target, "weekday": target.isoweekday(), "label": "大后天", "scope": "day"}
    if "后天" in text:
        target = today + timedelta(days=2)
        return {"date": target, "weekday": target.isoweekday(), "label": "后天", "scope": "day"}
    if "明天" in text:
        target = today + timedelta(days=1)
        return {"date": target, "weekday": target.isoweekday(), "label": "明天", "scope": "day"}
    if "今天" in text:
        return {"date": today, "weekday": today_weekday, "label": "今天", "scope": "day"}

    weekday_match = re.search(
        r"(下周|下星期|下礼拜|这周|本周|这星期|本星期|周|星期|礼拜)\s*([一二三四五六日天1-7])",
        text,
    )
    if weekday_match:
        prefix, char = weekday_match.group(1), weekday_match.group(2)
        target_weekday = int(char) if char.isdigit() else WEEKDAY_CHARS[char]
        if prefix in {"下周", "下星期", "下礼拜"}:
            target = monday + timedelta(days=7 + target_weekday - 1)
            label = f"下周{WEEKDAY_NAMES[target_weekday][1:]}"
        elif prefix in {"这周", "本周", "这星期", "本星期"}:
            target = monday + timedelta(days=target_weekday - 1)
            label = f"本周{WEEKDAY_NAMES[target_weekday][1:]}"
        else:
            delta = (target_weekday - today_weekday) % 7
            target = today + timedelta(days=delta)
            label = WEEKDAY_NAMES[target_weekday]
        return {"date": target, "weekday": target.isoweekday(), "label": label, "scope": "day"}

    if re.search(r"(下周|下星期|下礼拜)", text):
        target = monday + timedelta(days=7)
        return {"date": target, "weekday": 1, "label": "下周", "scope": "week"}
    if re.search(r"(这周|本周|这星期|本星期)", text):
        return {"date": monday, "weekday": 1, "label": "本周", "scope": "week"}
    if re.fullmatch(r"\s*(?:我的)?(?:课程表|课表|完整课表|一周课表)\s*[?？]?\s*", text):
        return {"date": monday, "weekday": 1, "label": "本周", "scope": "week"}
    return {"date": today, "weekday": today_weekday, "label": "今天", "scope": "day"}


# ---------------------------------------------------------------------------
# Schedule / calendar informational questions
# ---------------------------------------------------------------------------
def _parse_period_number(text: str) -> int | None:
    match = re.search(r"第\s*(\d{1,2}|[一二三四五六七八九十两]{1,3})\s*节", text)
    if not match:
        return None
    token = match.group(1)
    if token.isdigit():
        return int(token)
    if token == "十":
        return 10
    if "十" in token:
        left, _, right = token.partition("十")
        tens = _CN_DIGITS.get(left, 1) if left else 1
        ones = _CN_DIGITS.get(right, 0) if right else 0
        return tens * 10 + ones
    if len(token) == 1:
        return _CN_DIGITS.get(token)
    return None


def _fmt_date(value: date) -> str:
    return f"{value.isoformat()}（{WEEKDAY_NAMES[value.isoweekday()]}）"


def is_schedule_info_question(question: str) -> bool:
    text = str(question or "")
    if re.search(r"(第几周|第几教学周|几号开学|什么时候开学|开学日期|开学第一周|校历)", text):
        return True
    if re.search(r"(作息|时间表|午休|课间休息|一节课|一天.{0,4}几节|每天.{0,4}几节|共.{0,4}几节|第.{0,3}节.{0,6}(几点|时间|上课|下课)|放学时间|上课时间|下课时间)", text):
        return True
    if re.search(r"第\s*(\d{1,2}|[一二三四五六七八九十两]{1,3})\s*节", text):
        return True
    has_time_word = re.search(r"(几点上课|几点下课|几点放学|一天几节课|几节课)", text)
    if has_time_word and not re.search(r"(今天|明天|后天|周[一二三四五六日天]|星期[一二三四五六日天])", text):
        return True
    return False


def answer_schedule_info(
    question: str,
    *,
    term: dict[str, Any] | None,
    bell: dict[str, Any] | None,
    now: datetime,
) -> str | None:
    text = str(question or "").strip()
    if not text or not is_schedule_info_question(text):
        return None

    if re.search(r"(第几周|第几教学周|几号开学|什么时候开学|开学日期|开学第一周|校历)", text) and not re.search(r"(第\s*\d+\s*节|午休|作息)", text):
        if not term:
            return (
                "还没有设置校历，无法判断现在是第几周。\n\n"
                "请到「我的课表 → 校历与作息」填写**第一周开始日期（通常为周一）**和总周数；"
                "设置后我就能按当前周次筛选课表，并告诉你今天第几周、第几周放假。"
            )
        info = term_week_info(term, now.date())
        header = f"今天是 {_fmt_date(now.date())}。"
        start, end = info["start"], info["end"]
        if info["phase"] == "before":
            return (
                f"{header}\n\n本学期第 1 周从 {start.isoformat()} 开始，共 {int(term['total_weeks'])} 周，"
                f"目前尚未开学。"
            )
        if info["phase"] == "ended":
            return (
                f"{header}\n\n本学期共 {int(term['total_weeks'])} 周，第 1 周从 {start.isoformat()} 开始，"
                f"已于 {end.isoformat()} 结束。"
            )
        week = int(info["week"])
        week_start, week_end = term_week_date_range(term, week)
        offset = int(term.get("week_offset") or 0)
        extra = f"（已做周次校准偏移 {offset:+d}）" if offset else ""
        return (
            f"{header}\n\n"
            f"现在是 **第 {week} 周**（本周 {week_start.isoformat()} ~ {week_end.isoformat()}），"
            f"{term['name']} 共 {int(term['total_weeks'])} 周，第 1 周从 {start.isoformat()} 开始{extra}。"
        )

    # Bell schedule questions
    if not bell:
        return (
            "还没有设置作息时间，无法回答上下课时间、午休和每天节数。\n\n"
            "请到「我的课表 → 校历与作息」设置每天节数、第一节课时间、每节课时长、课间休息和午休时长；"
            "保存后课表查询会自动补齐每节课的具体时间。"
        )
    periods = bell.get("periods") or []
    by_number = {int(item["period"]): item for item in periods}
    lunch = bell_lunch_info(bell)
    class_minutes = int(bell["class_minutes"])
    break_minutes = int(bell["break_minutes"])

    period_no = _parse_period_number(text)
    if period_no is not None and re.search(r"(几点|时间|上课|下课|第\s*[\d一二三四五六七八九十两]+\s*节)", text):
        period = by_number.get(period_no)
        if not period:
            return f"当前作息每天安排 {len(periods)} 节课，没有第 {period_no} 节。"
        return (
            f"第 {period_no} 节：**{period['start']} - {period['end']}**"
            f"（每节 {class_minutes} 分钟，课间休息 {break_minutes} 分钟）。"
        )

    if "午休" in text:
        if not lunch:
            return "当前作息没有设置午休（午休位置为「不设午休」或午休时长为 0）。"
        return (
            f"午休安排在第 {lunch['after_period']} 节后：**{lunch['start']} 下课，{lunch['end']} 开始下一节课**，"
            f"午休时长 **{lunch['minutes']} 分钟**。"
        )

    if re.search(r"(一节课|课时).{0,8}(多久|多长|几分钟)|一节课多久|一节课多长时间|课时多长", text):
        return (
            f"每节课 **{class_minutes} 分钟**，正常课间休息 **{break_minutes} 分钟**"
            + (f"，午休 **{lunch['minutes']} 分钟**" if lunch else "，未设置午休")
            + f"；每天共 **{len(periods)} 节**。"
        )

    if re.search(r"(一天|每天|共).{0,4}几节|几节课", text):
        first, last = periods[0], periods[-1]
        lunch_text = f"，午休 {lunch['minutes']} 分钟（{lunch['start']}–{lunch['end']}）" if lunch else ""
        return (
            f"每天共 **{len(periods)} 节课**（{first['start']} 开始，{last['end']} 结束）{lunch_text}；"
            f"每节 {class_minutes} 分钟，课间休息 {break_minutes} 分钟。"
        )

    if re.search(r"(作息|时间表|时间安排)", text):
        lines = [f"当前作息「{bell['name']}」：每天 {len(periods)} 节，每节 {class_minutes} 分钟，课间 {break_minutes} 分钟。", ""]
        for index, period in enumerate(periods, start=1):
            lines.append(f"- 第 {period['period']} 节：{period['start']} - {period['end']}")
            if lunch and int(period["period"]) == lunch["after_period"]:
                lines.append(f"- **午休：{lunch['start']} - {lunch['end']}（{lunch['minutes']} 分钟）**")
        return "\n".join(lines)

    if re.search(r"(几点上课|几点下课|几点放学|上课时间|下课时间|放学时间)", text):
        first, last = periods[0], periods[-1]
        return (
            f"按当前作息，第 1 节 **{first['start']}** 上课，第 {last['period']} 节 **{last['end']}** 下课/放学"
            f"（每天 {len(periods)} 节，每节 {class_minutes} 分钟）。"
        )
    return None


__all__ = [
    "WEEKDAY_NAMES",
    "DEFAULT_BELL_CONFIG",
    "answer_schedule_info",
    "bell_lunch_info",
    "default_bell_settings",
    "generate_bell_periods",
    "is_schedule_info_question",
    "parse_hhmm",
    "parse_week_expression",
    "resolve_entry_times",
    "resolve_target",
    "term_week_date_range",
    "term_week_info",
    "week_matches",
]
