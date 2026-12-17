"""Safe CSV rendering with formula-injection protection and row limits."""

from __future__ import annotations

import csv
import io
from datetime import datetime
from typing import Any, Iterable, Sequence

from ..errors import ExportLimitExceeded

MAX_EXPORT_ROWS = 10_000


def csv_safe(value: Any) -> Any:
    """Neutralise spreadsheet formula prefixes in text cells."""

    if not isinstance(value, str):
        return value
    cleaned = value.replace("\x00", "").replace("\ufeff", "")
    probe = cleaned.lstrip(" \t\r\n")
    if probe.startswith(("=", "+", "-", "@")) or cleaned.startswith(("\t", "\r", "\n")):
        return "'" + cleaned
    return cleaned


def enforce_row_limit(rows: Sequence[Any], max_rows: int = MAX_EXPORT_ROWS) -> None:
    if len(rows) > max_rows:
        raise ExportLimitExceeded(
            f"Export contains more than {max_rows} rows; narrow the filters",
            details={"max_rows": max_rows},
        )


def build_csv_text(
    headers: Iterable[Any],
    rows: Iterable[Iterable[Any]],
    *,
    max_rows: int = MAX_EXPORT_ROWS,
    bom: bool = True,
) -> str:
    row_list = list(rows)
    enforce_row_limit(row_list, max_rows=max_rows)
    buffer = io.StringIO(newline="")
    writer = csv.writer(buffer, lineterminator="\r\n")
    writer.writerow([csv_safe(cell) for cell in headers])
    for row in row_list:
        writer.writerows([[csv_safe(cell) for cell in row]])
    text = buffer.getvalue()
    return ("\ufeff" + text) if bom else text


def build_csv_bytes(
    headers: Iterable[Any],
    rows: Iterable[Iterable[Any]],
    *,
    max_rows: int = MAX_EXPORT_ROWS,
    bom: bool = True,
) -> bytes:
    return build_csv_text(headers, rows, max_rows=max_rows, bom=bom).encode("utf-8")


def export_filename(prefix: str, now: datetime | None = None) -> str:
    timestamp = (now or datetime.now()).strftime("%Y%m%d-%H%M")
    return f"{prefix}-{timestamp}.csv"
