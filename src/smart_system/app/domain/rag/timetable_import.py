"""Smart timetable parsing for pasted text, tables, Excel rows and OCR output.

The parser is deterministic (no model required) and handles the common shapes:

* one course per line, e.g. ``周一 1-2节 数据库原理 教A101 张老师 1-16周``
* tab/comma separated schedule grids copied from Excel or the academic system
* per-cell text with line breaks (``课程名 / 地点 / 教师``)
* JSON arrays returned by a vision/chat model

When the text is too messy for the deterministic rules, callers may forward the
raw text to the user's configured chat model and feed the JSON result back
through :func:`entries_from_json`.
"""

from __future__ import annotations

import json
import re
import unicodedata
from typing import Any

WEEKDAY_CHARS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "日": 7, "天": 7}
WEEKDAY_NAMES = {1: "周一", 2: "周二", 3: "周三", 4: "周四", 5: "周五", 6: "周六", 7: "周日"}
_EN_WEEKDAYS = {
    "mon": 1, "monday": 1, "tue": 2, "tues": 2, "tuesday": 2,
    "wed": 3, "wednesday": 3, "thu": 4, "thur": 4, "thurs": 4, "thursday": 4,
    "fri": 5, "friday": 5, "sat": 6, "saturday": 6, "sun": 7, "sunday": 7,
}
_EMPTY_CELLS = {"", "-", "—", "–", "/", "无", "空", "暂无", "N/A", "n/a"}

_WEEKDAY_RE = re.compile(r"(?:周|星期|礼拜)\s*([一二三四五六日天1-7])")
_EN_DAY_RE = re.compile(r"\b(mon(?:day)?|tue(?:s|sday)?|wed(?:nesday)?|thu(?:r|rs|rsday)?|fri(?:day)?|sat(?:urday)?|sun(?:day)?)\b", re.I)
_PERIOD_RANGE_RE = re.compile(r"第?\s*(\d{1,2})\s*(?:[-~至到—–]|到)\s*(\d{1,2})\s*节")
_PERIOD_SINGLE_RE = re.compile(r"第?\s*(\d{1,2})\s*节")
_TIME_RANGE_RE = re.compile(r"(\d{1,2})\s*[:：]\s*(\d{2})\s*[-~至到—–]\s*(\d{1,2})\s*[:：]\s*(\d{2})")
_WEEKS_RE = re.compile(
    r"(?:第\s*)?(\d{1,2}(?:\s*[-~至到—–]\s*\d{1,2})?(?:\s*[,，、]\s*\d{1,2}(?:\s*[-~至到—–]\s*\d{1,2})?)*)\s*周(?![一二三四五六日天])"
)
_LOCATION_RE = re.compile(
    r"(教|楼|室|机房|馆|场|校区|实验|中心|A\d|B\d|C\d|D\d|[A-Za-z]\d{2,}|\d{3,}|线上|网课|在线|腾讯会议|Zoom|钉钉)",
    re.I,
)
_TEACHER_RE = re.compile(r"(老师|教授|讲师|助教|博士)$")
_ONLINE_LOCATIONS = {"线上", "网课", "在线", "腾讯会议", "钉钉", "zoom", "zoom会议"}
_PAREN_RE = re.compile(r"[（(][^）)]*[）)]")


def _clean(text: str) -> str:
    value = unicodedata.normalize("NFKC", str(text or ""))
    value = value.replace("\u3000", " ").replace("—", "-").replace("–", "-")
    return value


def normalize_weekday(value: Any) -> int | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return value if 1 <= value <= 7 else None
    text = _clean(str(value)).strip()
    if not text:
        return None
    if text.isdigit():
        number = int(text)
        return number if 1 <= number <= 7 else None
    match = _WEEKDAY_RE.search(text)
    if match:
        char = match.group(1)
        if char.isdigit():
            return int(char)
        return WEEKDAY_CHARS.get(char)
    english = _EN_WEEKDAYS.get(text.lower().rstrip("."))
    if english:
        return english
    match = _EN_DAY_RE.search(text)
    if match:
        return _EN_WEEKDAYS.get(match.group(1).lower())
    return None


def _extract_weekday(text: str) -> tuple[int | None, str]:
    match = _WEEKDAY_RE.search(text)
    if match:
        char = match.group(1)
        weekday = int(char) if char.isdigit() else WEEKDAY_CHARS.get(char)
        return weekday, (text[: match.start()] + " " + text[match.end() :]).strip()
    match = _EN_DAY_RE.search(text)
    if match:
        weekday = _EN_WEEKDAYS.get(match.group(1).lower())
        if weekday:
            return weekday, (text[: match.start()] + " " + text[match.end() :]).strip()
    return None, text


def _normalize_time(hour: str, minute: str) -> str:
    try:
        h, m = int(hour), int(minute)
    except ValueError:
        return ""
    if 0 <= h <= 23 and 0 <= m <= 59:
        return f"{h:02d}:{m:02d}"
    return ""


def _extract_periods(text: str) -> tuple[int | None, int | None, str]:
    match = _PERIOD_RANGE_RE.search(text)
    if match:
        start, end = int(match.group(1)), int(match.group(2))
        if 1 <= start <= 16 and 1 <= end <= 16:
            if start > end:
                start, end = end, start
            return start, end, (text[: match.start()] + " " + text[match.end() :]).strip()
    match = _PERIOD_SINGLE_RE.search(text)
    if match:
        value = int(match.group(1))
        if 1 <= value <= 16:
            return value, value, (text[: match.start()] + " " + text[match.end() :]).strip()
    return None, None, text


def _extract_times(text: str) -> tuple[str, str, str]:
    match = _TIME_RANGE_RE.search(text)
    if match:
        start = _normalize_time(match.group(1), match.group(2))
        end = _normalize_time(match.group(3), match.group(4))
        rest = (text[: match.start()] + " " + text[match.end() :]).strip()
        return start, end, rest
    return "", "", text


def _extract_weeks(text: str) -> tuple[str, str]:
    match = _WEEKS_RE.search(text)
    if not match:
        return "", text
    weeks = re.sub(r"\s+", "", match.group(1))
    weeks = re.sub(r"[~至到—–]", "-", weeks)
    weeks = weeks.replace("，", ",").replace("、", ",")
    return weeks, (text[: match.start()] + " " + text[match.end() :]).strip()


def _empty_entry(weekday: int) -> dict[str, Any]:
    return {
        "course_name": "",
        "weekday": weekday,
        "start_period": None,
        "end_period": None,
        "start_time": "",
        "end_time": "",
        "location": "",
        "teacher": "",
        "weeks": "",
        "note": "",
    }


def clean_course_name(value: str) -> str:
    text = _clean(value).strip()
    text = _PAREN_RE.sub(" ", text)
    text = text.strip("《》<>\"'“”‘’：:，,;；。.、- ")
    text = re.sub(r"\s+", " ", text)
    return text[:80]


def _parse_course_meta(
    text: str,
    *,
    weekday: int,
    start_period: int | None = None,
    end_period: int | None = None,
    start_time: str = "",
    end_time: str = "",
    weeks: str = "",
) -> dict[str, Any] | None:
    remaining = _clean(text)
    if not remaining or remaining in _EMPTY_CELLS:
        return None

    location_label = re.search(r"(?:上课地点|教室|地点)\s*[:：]?\s*([^\s,，;；]+)", remaining)
    teacher_label = re.search(r"(?:任课教师|教师|老师)\s*[:：]?\s*([^\s,，;；]+)", remaining)
    course_label = re.search(r"(?:课程名称|课程)\s*[:：]\s*([^\n,，;；]+)", remaining)
    labeled_location = ""
    labeled_teacher = ""
    labeled_course = ""
    if location_label:
        labeled_location = location_label.group(1)
        remaining = remaining.replace(location_label.group(0), " ")
    if teacher_label:
        labeled_teacher = teacher_label.group(1)
        remaining = remaining.replace(teacher_label.group(0), " ")
    if course_label:
        labeled_course = course_label.group(1).strip()
        remaining = remaining.replace(course_label.group(0), " ")

    extracted_weeks, remaining = _extract_weeks(remaining)
    if extracted_weeks:
        weeks = extracted_weeks
    p_start, p_end, remaining = _extract_periods(remaining)
    if p_start is not None:
        start_period, end_period = p_start, p_end
    t_start, t_end, remaining = _extract_times(remaining)
    if t_start:
        start_time, end_time = t_start, t_end

    remaining = _PAREN_RE.sub(" ", remaining)
    tokens = [token.strip("，,;；/|·•-") for token in re.split(r"[\s,，;；、|]+", remaining)]
    tokens = [token for token in tokens if token and token not in _EMPTY_CELLS]
    if not tokens and not labeled_course:
        return None

    location = labeled_location
    teacher = labeled_teacher
    course_parts: list[str] = []
    for token in tokens:
        if _TEACHER_RE.search(token) and not teacher:
            teacher = token
        elif not location and (token.lower() in _ONLINE_LOCATIONS or (_LOCATION_RE.search(token) and len(token) <= 24 and not re.search(r"[\u4e00-\u9fff]{5,}", token))):
            location = token
        elif not teacher and ("老师" in token or "教授" in token):
            teacher = token
        else:
            course_parts.append(token)

    course_name = clean_course_name(labeled_course or " ".join(course_parts))
    if not course_name:
        if location or teacher:
            # cell only contained room/teacher: cannot form a course
            return None
        return None
    entry = _empty_entry(weekday)
    entry.update(
        {
            "course_name": course_name,
            "start_period": start_period,
            "end_period": end_period,
            "start_time": start_time,
            "end_time": end_time,
            "location": location[:80],
            "teacher": teacher[:60],
            "weeks": weeks[:60],
        }
    )
    return entry


def parse_timetable_line(line: str) -> list[dict[str, Any]]:
    text = _clean(line).strip()
    if not text:
        return []
    weekday_tokens = _WEEKDAY_RE.findall(text) + _EN_DAY_RE.findall(text)
    if len(weekday_tokens) >= 2 and not _PERIOD_RANGE_RE.search(text) and not _PERIOD_SINGLE_RE.search(text) and not _TIME_RANGE_RE.search(text):
        return []
    if any(marker in text for marker in ("节次", "时间/星期", "课程表", "星期/节次")) and not _PERIOD_RANGE_RE.search(text) and not _PERIOD_SINGLE_RE.search(text):
        return []
    weekday, rest = _extract_weekday(text)
    if weekday is None:
        return []
    weeks, rest = _extract_weeks(rest)
    start_period, end_period, rest = _extract_periods(rest)
    start_time, end_time, rest = _extract_times(rest)
    if not rest.strip():
        return []
    entry = _parse_course_meta(
        rest,
        weekday=weekday,
        start_period=start_period,
        end_period=end_period,
        start_time=start_time,
        end_time=end_time,
        weeks=weeks,
    )
    return [entry] if entry else []


def _row_period_context(cells: list[str], weekday_columns: set[int]) -> dict[str, Any]:
    context_cells = [cell for index, cell in enumerate(cells) if index not in weekday_columns and cell]
    joined = " ".join(context_cells)
    weeks, joined = _extract_weeks(joined)
    start_period, end_period, joined = _extract_periods(joined)
    start_time, end_time, joined = _extract_times(joined)
    return {
        "start_period": start_period,
        "end_period": end_period,
        "start_time": start_time,
        "end_time": end_time,
        "weeks": weeks,
    }


def parse_grid_rows(rows: list[list[str]]) -> list[dict[str, Any]]:
    """Parse a schedule grid (rows of cells, e.g. Excel or copied tables)."""

    cleaned_rows = [
        [_clean(cell).strip() for cell in row]
        for row in rows
        if any(str(cell or "").strip() for cell in row)
    ]
    if not cleaned_rows:
        return []
    header_index = -1
    weekday_columns: dict[int, int] = {}
    for index, row in enumerate(cleaned_rows[:8]):
        mapping: dict[int, int] = {}
        for col, cell in enumerate(row):
            weekday = normalize_weekday(cell) if cell and len(cell) <= 12 else None
            if weekday and col not in mapping.values():
                mapping[col] = weekday
        if len(set(mapping.values())) >= 2:
            header_index = index
            weekday_columns = mapping
            break

    if header_index < 0:
        # Transpose row-oriented grids where the first column holds weekdays.
        first_col_days = {
            normalize_weekday(row[0])
            for row in cleaned_rows
            if row and normalize_weekday(row[0]) and len(row[0]) <= 12
        }
        if len(first_col_days) >= 2 and len(cleaned_rows[0]) >= 2:
            transposed = [list(column) for column in zip(*cleaned_rows)]
            return parse_grid_rows(transposed)
        return []

    entries: list[dict[str, Any]] = []
    for row in cleaned_rows[header_index + 1 :]:
        if not any(row):
            continue
        context = _row_period_context(row, set(weekday_columns.keys()))
        for col, weekday in weekday_columns.items():
            if col >= len(row):
                continue
            cell = row[col].strip()
            if cell in _EMPTY_CELLS:
                continue
            blocks = [block.strip() for block in re.split(r"\n\s*\n", cell) if block.strip()]
            for block in blocks or [cell]:
                # A cell usually holds one course; if lines contain explicit
                # course names separated by newlines we treat each non-meta
                # line group as its own entry only when periods are attached.
                entry = _parse_course_meta(
                    block,
                    weekday=weekday,
                    start_period=context["start_period"],
                    end_period=context["end_period"],
                    start_time=context["start_time"],
                    end_time=context["end_time"],
                    weeks=context["weeks"],
                )
                if entry and entry["course_name"]:
                    entries.append(entry)
    return entries


def _parse_block_lines(lines: list[str]) -> list[dict[str, Any]]:
    """Best-effort parser for OCR output where fields sit on separate lines."""

    entries: list[dict[str, Any]] = []
    current_weekday: int | None = None
    current_prefix = ""
    buffer: list[str] = []

    def flush() -> None:
        nonlocal buffer, current_prefix
        if current_weekday is None or not buffer:
            buffer = []
            return
        text = current_prefix + " " + " ".join(buffer)
        buffer = []
        current_prefix = ""
        weeks, text = _extract_weeks(text)
        start_period, end_period, text = _extract_periods(text)
        start_time, end_time, text = _extract_times(text)
        entry = _parse_course_meta(
            text,
            weekday=current_weekday,
            start_period=start_period,
            end_period=end_period,
            start_time=start_time,
            end_time=end_time,
            weeks=weeks,
        )
        if entry and entry["course_name"]:
            entries.append(entry)

    for raw in lines:
        line = _clean(raw).strip()
        if not line:
            flush()
            continue
        if len(_WEEKDAY_RE.findall(line)) + len(_EN_DAY_RE.findall(line)) >= 2:
            continue
        weekday_only = normalize_weekday(line) if len(line) <= 10 else None
        if weekday_only:
            flush()
            current_weekday = weekday_only
            continue
        weekday, rest = _extract_weekday(line)
        if weekday and rest and (re.search(r"\d", rest) or len(rest) >= 2):
            flush()
            current_weekday = weekday
            buffer.append(rest)
            continue
        if current_weekday is None:
            continue
        if not buffer and (line.isdigit() or re.fullmatch(r"第?\s*\d+\s*节", line)):
            current_prefix = line + " "
            continue
        if len(buffer) >= 4:
            flush()
        buffer.append(line)
    flush()
    return entries


def entries_from_json(raw: str | Any) -> list[dict[str, Any]]:
    data: Any = raw
    if isinstance(raw, str):
        text = raw.strip()
        text = re.sub(r"^```(?:json)?\s*|\s*```$", "", text, flags=re.I | re.S)
        data = None
        decoder = json.JSONDecoder()
        for match in re.finditer(r"[\[{]", text):
            try:
                parsed, _ = decoder.raw_decode(text[match.start() :])
            except json.JSONDecodeError:
                continue
            data = parsed
            break
        if data is None:
            try:
                data = json.loads(text)
            except json.JSONDecodeError:
                return []
    if isinstance(data, dict):
        for key in ("entries", "courses", "timetable", "items", "data", "result"):
            if isinstance(data.get(key), list):
                data = data[key]
                break
        else:
            data = [data] if ("course_name" in data or "course" in data or "name" in data) else []
    if not isinstance(data, list):
        return []

    entries: list[dict[str, Any]] = []
    for item in data:
        if not isinstance(item, dict):
            continue
        normalized = {str(key).strip().lower(): value for key, value in item.items()}

        def pick(*keys: str) -> Any:
            for key in keys:
                if key in normalized and normalized[key] not in (None, ""):
                    return normalized[key]
            return None

        weekday = normalize_weekday(
            pick("weekday", "day", "week_day", "星期", "周几", "day_of_week")
        )
        name = pick("course_name", "course", "name", "title", "课程", "课程名称", "课程名")
        if weekday is None or not name:
            continue
        start_period = _to_period(pick("start_period", "start_section", "begin_period", "开始节次", "start"))
        end_period = _to_period(pick("end_period", "end_section", "结束节次", "end"))
        if start_period and end_period and start_period > end_period:
            start_period, end_period = end_period, start_period
        if start_period and not end_period:
            end_period = start_period
        weeks_value = pick("weeks", "week_range", "周次", "weeks_text")
        weeks = str(weeks_value or "").strip()
        weeks = re.sub(r"\s+", "", weeks)
        weeks = re.sub(r"[~至到—–]", "-", weeks).replace("，", ",").replace("、", ",")
        if weeks.endswith("周"):
            weeks = weeks[:-1]
        if re.fullmatch(r"\d{1,2}-\d{1,2}", weeks) and weeks.endswith("-16"):
            pass
        entry = _empty_entry(weekday)
        entry.update(
            {
                "course_name": clean_course_name(str(name))[:80],
                "start_period": start_period,
                "end_period": end_period,
                "start_time": _clean_time(pick("start_time", "开始时间")),
                "end_time": _clean_time(pick("end_time", "结束时间")),
                "location": _short_text(pick("location", "classroom", "room", "place", "地点", "教室"), 80),
                "teacher": _short_text(pick("teacher", "instructor", "任课教师", "教师", "老师"), 60),
                "weeks": weeks[:60],
                "note": _short_text(pick("note", "备注", "notes"), 200),
            }
        )
        if entry["course_name"]:
            entries.append(entry)
    return entries


def _short_text(value: Any, limit: int) -> str:
    if value is None:
        return ""
    return _clean(str(value)).strip()[:limit]


def _to_period(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        number = int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None
    return number if 1 <= number <= 16 else None


def _clean_time(value: Any) -> str:
    if value is None or value == "":
        return ""
    text = _clean(str(value)).strip()
    match = re.fullmatch(r"(\d{1,2})[:：](\d{2})(?::\d{2})?", text)
    if match:
        return _normalize_time(match.group(1), match.group(2))
    return text[:10]


def parse_timetable_text(text: str) -> list[dict[str, Any]]:
    raw = _clean(text)
    if not raw.strip():
        return []

    stripped = raw.strip()
    if stripped.startswith(("[", "{", "```")):
        from_json = entries_from_json(stripped)
        if from_json:
            return from_json

    lines = [line.strip() for line in raw.splitlines() if line.strip()]
    if not lines:
        return []

    # Tab/comma separated grid copied from Excel or the academic system.
    for delimiter in ("\t", ","):
        if any(delimiter in line for line in lines):
            rows = [
                [cell.strip() for cell in (line.split(delimiter) if delimiter in line else [line])]
                for line in lines
            ]
            grid_entries = parse_grid_rows(rows)
            if grid_entries:
                return grid_entries

    entries: list[dict[str, Any]] = []
    for line in lines:
        entries.extend(parse_timetable_line(line))
    if entries:
        return entries

    block_entries = _parse_block_lines(lines)
    if block_entries:
        return block_entries

    # Whitespace-aligned tables (multiple columns separated by 2+ spaces).
    spaced_rows = []
    valid_spaces = False
    for line in lines:
        cells = [cell.strip() for cell in re.split(r"\s{2,}", line) if cell.strip()]
        if len(cells) >= 2:
            valid_spaces = True
        spaced_rows.append(cells)
    if valid_spaces:
        grid_entries = parse_grid_rows(spaced_rows)
        if grid_entries:
            return grid_entries
    return []


def dedupe_entries(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[Any, ...]] = set()
    result: list[dict[str, Any]] = []
    for entry in entries:
        key = (
            entry.get("course_name"),
            entry.get("weekday"),
            entry.get("start_period"),
            entry.get("end_period"),
            entry.get("start_time"),
            entry.get("location"),
        )
        if key in seen or not entry.get("course_name"):
            continue
        seen.add(key)
        result.append(entry)
    return result


__all__ = [
    "clean_course_name",
    "dedupe_entries",
    "entries_from_json",
    "normalize_weekday",
    "parse_grid_rows",
    "parse_timetable_line",
    "parse_timetable_text",
]
