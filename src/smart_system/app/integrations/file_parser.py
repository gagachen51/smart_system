"""Parse chat attachments (documents, slides, sheets and media) into plain text.

Documents (``.docx`` / ``.pdf`` / ``.pptx`` / ``.xlsx`` / ``.csv`` / text) are
parsed with pure-Python libraries; audio and video files are transcribed
locally with ``faster-whisper`` (CPU, int8).  Nothing here touches the network
except the one-time model download from Hugging Face (mirror supported via
``HF_ENDPOINT``); callers may pre-seed ``var/models/whisper`` for offline use.
"""

from __future__ import annotations

import csv
import io
import os
import tempfile
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any

MAX_ATTACHMENT_BYTES = 50 * 1024 * 1024
MAX_EXTRACT_CHARS = 200_000
MAX_SHEET_ROWS = 2000
MAX_TEXT_LINE = 4000

TEXT_KINDS = {
    ".txt": "text",
    ".md": "text",
    ".markdown": "text",
    ".json": "text",
    ".log": "text",
    ".yaml": "text",
    ".yml": "text",
    ".xml": "text",
    ".html": "text",
    ".htm": "text",
}
DOC_KINDS = {".docx": "docx"}
PDF_KINDS = {".pdf": "pdf"}
SLIDE_KINDS = {".pptx": "pptx"}
SHEET_KINDS = {".xlsx": "xlsx", ".xlsm": "xlsx"}
TABLE_TEXT_KINDS = {".csv": "csv", ".tsv": "csv"}
AUDIO_KINDS = {".mp3": "audio", ".wav": "audio", ".m4a": "audio", ".ogg": "audio", ".flac": "audio", ".aac": "audio"}
VIDEO_KINDS = {".mp4": "video", ".m4v": "video", ".mov": "video", ".webm": "video", ".mkv": "video"}

LEGACY_HINTS = {
    ".doc": "暂不支持旧版 .doc，请用 Word 另存为 .docx 后再上传",
    ".ppt": "暂不支持旧版 .ppt，请用 PowerPoint 另存为 .pptx 后再上传",
    ".xls": "暂不支持旧版 .xls，请用 Excel 另存为 .xlsx 后再上传",
    ".wma": "暂不支持 .wma，请转换为 MP3 或 M4A 后再上传",
    ".avi": "暂不支持 .avi，请转换为 MP4 后再上传",
}

SUPPORTED_HINT = (
    "支持 PDF、Word(.docx)、PPT(.pptx)、Excel(.xlsx)、TXT/MD/CSV 以及 MP3/WAV/M4A/MP4 等音视频"
)

_KIND_BY_EXT: dict[str, str] = {}
for _table in (TEXT_KINDS, DOC_KINDS, PDF_KINDS, SLIDE_KINDS, SHEET_KINDS, TABLE_TEXT_KINDS, AUDIO_KINDS, VIDEO_KINDS):
    _KIND_BY_EXT.update(_table)


@dataclass(slots=True)
class ParsedAttachment:
    kind: str
    text: str
    meta: dict[str, Any]

    def char_count(self) -> int:
        return len(self.text)


def normalize_extension(filename: str) -> str:
    return Path(filename or "").suffix.lower().strip()


def detect_kind(filename: str) -> str | None:
    return _KIND_BY_EXT.get(normalize_extension(filename))


def parse_attachment(
    filename: str,
    data: bytes,
    *,
    asr_model_dir: str | Path | None = None,
    asr_model: str = "small",
) -> ParsedAttachment:
    """Extract searchable text from an uploaded file.

    Raises ``ValueError`` with a user-facing message when the file cannot be
    parsed (unsupported format, empty text, corrupt file, ASR unavailable).
    """

    ext = normalize_extension(filename)
    if ext in LEGACY_HINTS:
        raise ValueError(LEGACY_HINTS[ext])
    kind = _KIND_BY_EXT.get(ext)
    if kind is None:
        raise ValueError(f"不支持的文件类型 {ext or '（无扩展名）'}。{SUPPORTED_HINT}")
    if not data:
        raise ValueError("文件内容为空")
    if len(data) > MAX_ATTACHMENT_BYTES:
        raise ValueError("文件超过 50MB 上限")

    if kind in {"docx", "pdf", "pptx", "xlsx", "csv", "text"}:
        try:
            if kind == "docx":
                parsed = _parse_docx(data)
            elif kind == "pdf":
                parsed = _parse_pdf(data)
            elif kind == "pptx":
                parsed = _parse_pptx(data)
            elif kind == "xlsx":
                parsed = _parse_xlsx(data)
            elif kind == "csv":
                parsed = _parse_csv(data)
            else:
                parsed = _parse_text(data)
        except ValueError:
            raise
        except Exception as exc:  # library-specific errors -> user-facing message
            raise ValueError(f"文件解析失败：{exc}") from exc
        if not parsed.text.strip():
            if kind == "pdf":
                raise ValueError("PDF 中没有可提取的文字（可能是纯图片扫描件或空白页）")
            raise ValueError("文件中没有可提取的文字内容")
        return _truncate(parsed)

    # Audio / video need the local ASR model.
    text, detail = _transcribe_media(
        data, filename=filename, kind=kind, model_dir=asr_model_dir, model_name=asr_model
    )
    if not text.strip():
        raise ValueError("没有识别到语音内容（可能是静音或纯音乐）")
    return _truncate(ParsedAttachment(kind=kind, text=text, meta=detail))


def _truncate(parsed: ParsedAttachment) -> ParsedAttachment:
    if len(parsed.text) <= MAX_EXTRACT_CHARS:
        return parsed
    cut = parsed.text[:MAX_EXTRACT_CHARS].rstrip()
    meta = {**parsed.meta, "truncated": True}
    return ParsedAttachment(kind=parsed.kind, text=cut + "\n\n（内容过长，已截取前 20 万字）", meta=meta)


def _decode_text(data: bytes) -> str:
    encodings = ["utf-8-sig", "utf-8"]
    if data[:2] in {b"\xff\xfe", b"\xfe\xff"}:
        encodings.append("utf-16")
    encodings.append("gb18030")
    for encoding in encodings:
        try:
            return data.decode(encoding)
        except (UnicodeDecodeError, UnicodeError):
            continue
    return data.decode("utf-8", errors="ignore")


def _parse_text(data: bytes) -> ParsedAttachment:
    text = _decode_text(data).replace("\r\n", "\n").replace("\r", "\n")
    lines = [line[:MAX_TEXT_LINE] for line in text.split("\n")]
    return ParsedAttachment(kind="text", text="\n".join(lines).strip(), meta={})


def _parse_csv(data: bytes) -> ParsedAttachment:
    text = _decode_text(data)
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows: list[str] = []
    for index, row in enumerate(csv.reader(io.StringIO(text), dialect)):
        if index >= MAX_SHEET_ROWS:
            rows.append(f"…（超过 {MAX_SHEET_ROWS} 行已截断）")
            break
        cells = [cell.strip().replace("\n", " ") for cell in row]
        if any(cells):
            rows.append(" | ".join(cells))
    return ParsedAttachment(kind="csv", text="\n".join(rows).strip(), meta={"rows": len(rows)})


def _parse_docx(data: bytes) -> ParsedAttachment:
    import docx  # python-docx

    document = docx.Document(io.BytesIO(data))
    blocks: list[str] = []
    for paragraph in document.paragraphs:
        text = paragraph.text.strip()
        if not text:
            continue
        style = (getattr(paragraph.style, "name", "") or "").lower()
        if style.startswith("heading") or style.startswith("标题"):
            blocks.append(f"## {text}")
        else:
            blocks.append(text)
    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
            if any(cells):
                blocks.append(" | ".join(cells))
    return ParsedAttachment(kind="docx", text="\n\n".join(blocks).strip(), meta={"paragraphs": len(blocks)})


def _parse_pdf(data: bytes) -> ParsedAttachment:
    from pypdf import PdfReader

    reader = PdfReader(io.BytesIO(data))
    if reader.is_encrypted:
        try:
            reader.decrypt("")
        except Exception as exc:  # pragma: no cover - depends on PDFs
            raise ValueError("PDF 已加密，无法读取内容，请先去除密码后再上传") from exc
    pages = len(reader.pages)
    blocks: list[str] = []
    ocr_pages = 0
    for index, page in enumerate(reader.pages):
        try:
            text = (page.extract_text() or "").strip()
        except Exception:
            text = ""
        if not text:
            text = _ocr_pdf_page(page)
            if text.strip():
                ocr_pages += 1
        if text.strip():
            blocks.append(f"[第 {index + 1} 页]\n{text.strip()}")
    meta = {"pages": pages}
    if ocr_pages:
        meta["ocr_pages"] = ocr_pages
    return ParsedAttachment(kind="pdf", text="\n\n".join(blocks).strip(), meta=meta)


def _ocr_pdf_page(page: Any) -> str:
    """Best-effort OCR for scanned PDF pages using embedded images."""

    try:
        from .ocr import ocr_image_bytes

        texts: list[str] = []
        for image in page.images:
            raw = getattr(image, "data", b"") or b""
            if len(raw) < 2048:
                continue
            try:
                text = ocr_image_bytes(raw).strip()
            except Exception:
                continue
            if text:
                texts.append(text)
        return "\n".join(texts)
    except Exception:
        return ""


def _parse_pptx(data: bytes) -> ParsedAttachment:
    from pptx import Presentation

    presentation = Presentation(io.BytesIO(data))
    blocks: list[str] = []
    for index, slide in enumerate(presentation.slides):
        lines: list[str] = []

        def _collect(shape: Any) -> None:
            if getattr(shape, "has_text_frame", False) and shape.has_text_frame:
                for paragraph in shape.text_frame.paragraphs:
                    text = paragraph.text.strip()
                    if text:
                        lines.append(text)
            if getattr(shape, "has_table", False) and shape.has_table:
                for row in shape.table.rows:
                    cells = [cell.text.strip().replace("\n", " ") for cell in row.cells]
                    if any(cells):
                        lines.append(" | ".join(cells))
            if getattr(shape, "shapes", None) is not None:
                for child in shape.shapes:
                    _collect(child)

        for shape in slide.shapes:
            _collect(shape)
        notes = ""
        try:
            if slide.has_notes_slide and slide.notes_slide.notes_text_frame is not None:
                notes = (slide.notes_slide.notes_text_frame.text or "").strip()
        except Exception:
            notes = ""
        if notes:
            lines.append(f"（备注）{notes}")
        if lines:
            blocks.append(f"[幻灯片 {index + 1}]\n" + "\n".join(lines))
    return ParsedAttachment(
        kind="pptx", text="\n\n".join(blocks).strip(), meta={"slides": len(presentation.slides)}
    )


def _parse_xlsx(data: bytes) -> ParsedAttachment:
    from openpyxl import load_workbook

    workbook = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    blocks: list[str] = []
    truncated = False
    sheet_count = len(workbook.worksheets)
    try:
        for sheet in workbook.worksheets:
            rows: list[str] = []
            for index, row in enumerate(sheet.iter_rows(values_only=True)):
                if index >= MAX_SHEET_ROWS:
                    truncated = True
                    rows.append(f"…（超过 {MAX_SHEET_ROWS} 行已截断）")
                    break
                cells = ["" if value is None else str(value).strip() for value in row]
                if any(cells):
                    rows.append(" | ".join(cells))
            if rows:
                blocks.append(f"[工作表：{sheet.title}]\n" + "\n".join(rows))
    finally:
        workbook.close()
    meta: dict[str, Any] = {"sheets": sheet_count}
    if truncated:
        meta["truncated_rows"] = True
    return ParsedAttachment(kind="xlsx", text="\n\n".join(blocks).strip(), meta=meta)


# ---------------------------------------------------------------------------
# Audio / video transcription (faster-whisper, local CPU)
# ---------------------------------------------------------------------------
_asr_lock = threading.Lock()
_asr_models: dict[tuple[str, str], Any] = {}

ASR_PROMPT = "以下是普通话的句子，使用简体中文。"


def _load_asr_model(model_name: str, model_dir: str | Path | None) -> Any:
    try:
        from faster_whisper import WhisperModel
    except Exception as exc:  # pragma: no cover - optional dependency
        raise ValueError("未安装本地语音转写组件（faster-whisper），无法解析音频/视频") from exc

    root = str(model_dir or Path("var") / "models" / "whisper")
    os.makedirs(root, exist_ok=True)
    if not os.getenv("HF_ENDPOINT"):
        os.environ["HF_ENDPOINT"] = "https://hf-mirror.com"
    key = (model_name, root)
    with _asr_lock:
        cached = _asr_models.get(key)
        if cached is not None:
            return cached
        try:
            model = WhisperModel(model_name, device="cpu", compute_type="int8", download_root=root)
        except Exception as exc:  # network down / model missing
            raise ValueError(
                f"本地语音模型（{model_name}）加载失败，首次使用需联网下载模型到 {root}；"
                f"请检查网络或配置 HF_ENDPOINT 镜像后重试。详情：{exc}"
            ) from exc
        _asr_models[key] = model
        return model


def _timestamp(seconds: float) -> str:
    total = int(max(0.0, seconds))
    return f"{total // 60:02d}:{total % 60:02d}"


def transcribe_media(
    data: bytes,
    *,
    filename: str,
    model_dir: str | Path | None = None,
    model_name: str = "small",
) -> tuple[str, dict[str, Any]]:
    """Transcribe an audio/video blob; returns ``(text, meta)``."""

    ext = normalize_extension(filename) or ".mp3"
    model = _load_asr_model(model_name, model_dir)
    handle = tempfile.NamedTemporaryFile(suffix=ext, delete=False)
    try:
        handle.write(data)
        handle.close()
        try:
            segments, info = model.transcribe(
                handle.name, beam_size=2, initial_prompt=ASR_PROMPT, vad_filter=False
            )
            lines: list[str] = []
            for segment in segments:
                text = (segment.text or "").strip()
                if text:
                    lines.append(f"[{_timestamp(segment.start)}] {text}")
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"音视频转写失败：{exc}") from exc
    finally:
        try:
            handle.close()
        except Exception:
            pass
        try:
            os.unlink(handle.name)
        except OSError:
            pass
    meta: dict[str, Any] = {"language": getattr(info, "language", "") or ""}
    duration = getattr(info, "duration", 0) or 0
    if duration:
        meta["duration_seconds"] = int(duration)
    return "\n".join(lines), meta


def _transcribe_media(
    data: bytes, *, filename: str, kind: str, model_dir: str | Path | None, model_name: str
) -> tuple[str, dict[str, Any]]:
    return transcribe_media(data, filename=filename, model_dir=model_dir, model_name=model_name)


__all__ = [
    "MAX_ATTACHMENT_BYTES",
    "ParsedAttachment",
    "SUPPORTED_HINT",
    "detect_kind",
    "normalize_extension",
    "parse_attachment",
    "transcribe_media",
]
