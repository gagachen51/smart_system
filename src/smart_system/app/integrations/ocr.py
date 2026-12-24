"""Local OCR helper for timetable screenshots/photos (optional dependency).

RapidOCR returns text boxes in arbitrary order.  For timetable images we
reconstruct the table by locating the weekday header row, assigning every text
box to its weekday column and grouping boxes into visual rows / period blocks.
When the layout is not a table we fall back to y/x-ordered plain text.
"""

from __future__ import annotations

import io
import re
import threading
from statistics import median

_lock = threading.Lock()
_engine = None

_WEEKDAY_CELL = re.compile(r"^(?:周|星期|礼拜)\s*([一二三四五六日天])$")
_WEEKDAY_CHARS = {"一": 1, "二": 2, "三": 3, "四": 4, "五": 5, "六": 6, "日": 7, "天": 7}
_PERIOD_START = re.compile(r"(?:\d+\s*[-~至到]\s*\d+\s*节|第?\s*\d+\s*节|\d{1,2}:\d{2}|上午|下午|晚上|早自习|第[一二三四五六七八九十]+节)")


def _run_ocr(image):
    global _engine
    import numpy as np
    from rapidocr_onnxruntime import RapidOCR

    with _lock:
        if _engine is None:
            _engine = RapidOCR()
    try:
        result, _ = _engine(np.array(image))
    except Exception as exc:
        raise RuntimeError(f"图片文字识别失败：{exc}") from exc
    return result or []


def _boxes(result) -> list[dict]:
    items = []
    for raw in result:
        if not isinstance(raw, (list, tuple)) or len(raw) < 2:
            continue
        box, text = raw[0], raw[1]
        text = str(text or "").strip()
        if not text or not isinstance(box, (list, tuple)) or not box:
            continue
        try:
            xs = [float(point[0]) for point in box]
            ys = [float(point[1]) for point in box]
        except Exception:
            continue
        x0, x1, y0, y1 = min(xs), max(xs), min(ys), max(ys)
        items.append(
            {
                "text": text,
                "x0": x0,
                "x1": x1,
                "y0": y0,
                "y1": y1,
                "xc": (x0 + x1) / 2.0,
                "yc": (y0 + y1) / 2.0,
                "h": max(8.0, y1 - y0),
            }
        )
    return items


def _plain_text(items: list[dict]) -> str:
    """Reading order: group boxes into visual rows by y, then sort by x."""

    if not items:
        return ""
    ordered = sorted(items, key=lambda item: (item["yc"], item["xc"]))
    rows: list[list[dict]] = []
    base_height = median(item["h"] for item in ordered)
    tolerance = max(8.0, base_height * 0.55)
    for item in ordered:
        if rows and abs(item["yc"] - sum(entry["yc"] for entry in rows[-1]) / len(rows[-1])) <= tolerance:
            rows[-1].append(item)
        else:
            rows.append([item])
    lines = []
    for row in rows:
        row.sort(key=lambda item: item["xc"])
        lines.append("\t".join(item["text"] for item in row))
    return "\n".join(lines)


def _reconstruct_grid(items: list[dict]) -> str | None:
    if len(items) < 4:
        return None
    header_candidates = []
    for item in items:
        match = _WEEKDAY_CELL.match(item["text"].strip())
        if match:
            header_candidates.append((item, _WEEKDAY_CHARS[match.group(1)]))
    if len(header_candidates) < 2:
        return None

    # Pick the largest cluster of weekday labels sharing the same y (header row).
    best: list[tuple[dict, int]] = []
    for anchor, _ in header_candidates:
        cluster = [
            pair
            for pair in header_candidates
            if abs(pair[0]["yc"] - anchor["yc"]) <= max(16.0, anchor["h"] * 0.8)
        ]
        if len(cluster) > len(best):
            best = cluster
    if len(best) < 2:
        return None
    best.sort(key=lambda pair: pair[0]["xc"])
    headers: list[tuple[float, int, str]] = []
    for item, weekday in best:
        if headers and abs(item["xc"] - headers[-1][0]) < max(12.0, item["h"] * 0.5):
            continue
        headers.append((item["xc"], weekday, item["text"]))
    if len(headers) < 2:
        return None
    header_ids = {id(pair[0]) for pair in best}
    header_centers = [item[0] for item in headers]
    gaps = [header_centers[i + 1] - header_centers[i] for i in range(len(header_centers) - 1)]
    col_width = median(gaps) if gaps else max(item["h"] * 4 for item in items)
    left_boundary = header_centers[0] - col_width * 0.55
    boundaries = [
        (header_centers[i] + header_centers[i + 1]) / 2.0 for i in range(len(header_centers) - 1)
    ]

    def column_of(xc: float) -> int:
        if xc < left_boundary:
            return 0
        column = 1
        for boundary in boundaries:
            if xc >= boundary:
                column += 1
            else:
                break
        return min(column, len(headers))

    header_like = {"节次", "时间", "星期", "课程表", "时间/节次", "节次/时间"}
    body = [
        item
        for item in items
        if id(item) not in header_ids
        and not _WEEKDAY_CELL.match(item["text"].strip())
        and item["text"].strip() not in header_like
    ]
    if not body:
        return None
    height = median(item["h"] for item in body)

    # Period labels in the first column define vertical blocks.  In merged-cell
    # timetables the label is vertically centred, so rows must be assigned to
    # the nearest label rather than grouped by exact y.
    anchors = sorted(
        (
            item
            for item in body
            if column_of(item["xc"]) == 0 and _PERIOD_START.search(item["text"].strip())
        ),
        key=lambda item: item["yc"],
    )
    if not anchors:
        return None
    anchor_groups: list[list[dict]] = []
    for item in anchors:
        if anchor_groups and abs(item["yc"] - anchor_groups[-1][-1]["yc"]) <= height * 1.8:
            anchor_groups[-1].append(item)
        else:
            anchor_groups.append([item])
    centers = [sum(entry["yc"] for entry in group) / len(group) for group in anchor_groups]
    split_bounds = [(centers[i] + centers[i + 1]) / 2.0 for i in range(len(centers) - 1)]

    def block_of(yc: float) -> int:
        block = 0
        for bound in split_bounds:
            if yc > bound:
                block += 1
            else:
                break
        return block

    blocks: list[dict[int, list[dict]]] = [{} for _ in anchor_groups]
    for item in body:
        block = block_of(item["yc"])
        column = column_of(item["xc"])
        blocks[block].setdefault(column, []).append(item)

    lines = ["\t".join(["节次"] + [header[2] for header in headers])]
    weekday_cells = 0
    for cells in blocks:
        row: list[str] = []
        for column in range(len(headers) + 1):
            entries = cells.get(column, [])
            entries.sort(key=lambda entry: (round(entry["y0"] / 6.0), entry["x0"]))
            parts = []
            for entry in entries:
                text = entry["text"].replace("\t", " ").strip()
                if text and (not parts or text != parts[-1]):
                    parts.append(text)
            if column > 0 and parts:
                weekday_cells += 1
            row.append(" ".join(parts))
        if any(row):
            lines.append("\t".join(row))
    if weekday_cells == 0:
        return None
    return "\n".join(lines)


def ocr_image_bytes(data: bytes) -> str:
    """Return recognised timetable text (TSV grid when a table is detected)."""

    try:
        import numpy as np
        from PIL import Image
    except Exception as exc:  # pragma: no cover - optional wheels
        raise RuntimeError("本地 OCR 组件未安装（pillow / numpy / rapidocr-onnxruntime）") from exc

    try:
        image = Image.open(io.BytesIO(data)).convert("RGB")
    except Exception as exc:
        raise RuntimeError("无法读取图片，请确认文件是 PNG/JPG/WebP 等常见格式") from exc

    max_side = 2600
    if max(image.size) > max_side:
        ratio = max_side / max(image.size)
        image = image.resize((max(1, int(image.width * ratio)), max(1, int(image.height * ratio))))

    result = _run_ocr(image)
    items = _boxes(result)
    if not items:
        return ""
    grid = _reconstruct_grid(items)
    if grid:
        return grid
    return _plain_text(items)


__all__ = ["ocr_image_bytes"]
