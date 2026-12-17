"""Small framework-free metric helpers."""

from __future__ import annotations

from datetime import date, timedelta


def rate(part: int, total: int) -> float:
    return round(part / total, 4) if total else 0.0


def percent(part: int, total: int) -> float:
    return round(part * 100.0 / total, 1) if total else 0.0


def date_range(date_from: date, date_to: date) -> list[date]:
    if date_to < date_from:
        return []
    days = (date_to - date_from).days
    return [date_from + timedelta(days=offset) for offset in range(days + 1)]
