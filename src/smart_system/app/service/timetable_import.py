"""Smart timetable import service: deterministic parsing + optional model/OCR."""

from __future__ import annotations

import base64
import io
import re
from typing import Any

from ...core.errors import ValidationFailed
from ..domain.rag.timetable_import import (
    dedupe_entries,
    entries_from_json,
    parse_grid_rows,
    parse_timetable_text,
)

MAX_IMPORT_BYTES = 10 * 1024 * 1024
MAX_IMPORT_TEXT = 50_000
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}
TEXT_SUFFIXES = {".csv", ".tsv", ".txt", ".md", ".json"}
EXCEL_SUFFIXES = {".xlsx", ".xlsm"}
MIME_BY_SUFFIX = {
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
    ".bmp": "image/bmp",
    ".gif": "image/gif",
}

STRUCTURE_SYSTEM_PROMPT = """你是课表解析助手。请从用户提供的课表文本或 OCR 结果中提取全部课程安排。
只返回一个 JSON 数组，不要输出解释、Markdown 代码块或多余文字。
数组每一项使用以下字段：
- course_name: 课程名称（字符串，必填）
- weekday: 星期几，1=周一 … 7=周日（整数，必填）
- start_period: 开始节次（整数或 null）
- end_period: 结束节次（整数或 null）
- start_time: 开始时间 HH:MM（字符串，未知留空）
- end_time: 结束时间 HH:MM（字符串，未知留空）
- location: 上课地点（字符串，未知留空）
- teacher: 任课教师（字符串，未知留空）
- weeks: 周次，如 "1-16"（字符串，未知留空）
同一门课在一周内不同时间有多条安排时，请输出多条记录。"""

VISION_USER_PROMPT = """这是一张课程表图片。请逐格识别其中的课程安排，按系统要求输出 JSON 数组。
注意：表头通常是星期（周一至周日），行首通常是节次或时间；请把每个单元格里的课程名、地点、教师、周次对应到正确的星期和节次。"""


def _safe_str(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


class TimetableImportService:
    def __init__(self, ctx: Any) -> None:
        self.ctx = ctx

    # ------------------------------------------------------------------
    # Provider helpers
    # ------------------------------------------------------------------
    def _chat_provider(self, account_id: str) -> dict[str, Any] | None:
        with self.ctx.engine(write=False) as engine:
            return engine.provider_runtime(account_id, "chat")

    def _model_structure_text(
        self, account_id: str, text: str, provider: dict[str, Any] | None
    ) -> tuple[list[dict[str, Any]], str | None]:
        if provider is None:
            return [], None
        try:
            reply = self.ctx.gateway.chat(
                [
                    {"role": "system", "content": STRUCTURE_SYSTEM_PROMPT},
                    {"role": "user", "content": f"课表文本：\n{text[:12000]}"},
                ],
                provider,
                temperature=0.1,
                max_tokens=4000,
            )
        except Exception as exc:
            return [], f"模型解析失败：{exc}"
        return entries_from_json(reply), None

    def _model_vision(
        self, data: bytes, mime: str, provider: dict[str, Any] | None
    ) -> tuple[list[dict[str, Any]], str | None]:
        if provider is None:
            return [], None
        data_url = f"data:{mime};base64,{base64.b64encode(data).decode('ascii')}"
        try:
            reply = self.ctx.gateway.chat(
                [
                    {"role": "system", "content": STRUCTURE_SYSTEM_PROMPT},
                    {
                        "role": "user",
                        "content": [
                            {"type": "text", "text": VISION_USER_PROMPT},
                            {"type": "image_url", "image_url": {"url": data_url}},
                        ],
                    },
                ],
                provider,
                temperature=0.1,
                max_tokens=4000,
            )
        except Exception as exc:
            return [], f"视觉模型识别失败：{exc}"
        return entries_from_json(reply), None

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def parse_text(self, account_id: str, text: str) -> dict[str, Any]:
        cleaned = str(text or "").strip()
        if not cleaned:
            raise ValidationFailed("请粘贴课表文字或表格内容")
        if len(cleaned) > MAX_IMPORT_TEXT:
            raise ValidationFailed(f"课表文本过长（最多 {MAX_IMPORT_TEXT} 字符）")
        warnings: list[str] = []
        entries = dedupe_entries(parse_timetable_text(cleaned))
        if entries:
            return self._result(entries, source="text", used_model=False, warnings=warnings)
        provider = self._chat_provider(account_id)
        if provider is None:
            warnings.append("规则解析没有识别到课程；配置对话模型后可自动理解更自由的课表文本。")
            return self._result([], source="text", used_model=False, warnings=warnings)
        entries, error = self._model_structure_text(account_id, cleaned, provider)
        if error:
            warnings.append(error)
        entries = dedupe_entries(entries)
        if not entries:
            warnings.append("没有识别到课程安排，请检查内容是否包含星期、节次和课程名。")
        return self._result(
            entries,
            source="model" if entries else "text",
            used_model=bool(entries),
            warnings=warnings,
        )

    def parse_file(
        self,
        account_id: str,
        *,
        filename: str,
        content_type: str,
        data: bytes,
    ) -> dict[str, Any]:
        name = str(filename or "课表").strip()
        suffix = ("." + name.rsplit(".", 1)[1].lower()) if "." in name else ""
        if not data:
            raise ValidationFailed("上传的文件为空")
        if len(data) > MAX_IMPORT_BYTES:
            raise ValidationFailed("文件过大，请上传 10MB 以内的课表图片或表格")
        if suffix in IMAGE_SUFFIXES or (content_type or "").lower().startswith("image/"):
            return self._parse_image(account_id, name, suffix, content_type, data)
        if suffix in EXCEL_SUFFIXES:
            return self._parse_excel(account_id, data)
        if suffix in TEXT_SUFFIXES:
            return self.parse_text(account_id, self._decode_text(data))
        raise ValidationFailed(
            "不支持的文件类型；支持课表图片（PNG/JPG/WebP）、Excel（xlsx）、CSV/TXT/MD/JSON"
        )

    # ------------------------------------------------------------------
    # Format handlers
    # ------------------------------------------------------------------
    @staticmethod
    def _result(
        entries: list[dict[str, Any]],
        *,
        source: str,
        used_model: bool,
        warnings: list[str],
        raw_text: str = "",
    ) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "entries": entries,
            "count": len(entries),
            "source": source,
            "used_model": used_model,
            "warnings": warnings,
        }
        if raw_text:
            payload["raw_text"] = raw_text[:4000]
        return payload

    @staticmethod
    def _decode_text(data: bytes) -> str:
        for encoding in ("utf-8-sig", "utf-8", "gb18030", "gbk"):
            try:
                return data.decode(encoding)
            except UnicodeDecodeError:
                continue
        return data.decode("utf-8", errors="ignore")

    def _parse_image(
        self,
        account_id: str,
        name: str,
        suffix: str,
        content_type: str,
        data: bytes,
    ) -> dict[str, Any]:
        mime = (content_type or "").split(";")[0].strip().lower()
        if not mime.startswith("image/"):
            mime = MIME_BY_SUFFIX.get(suffix, "image/png")
        provider = self._chat_provider(account_id)
        vision_enabled = bool(provider and (provider.get("extra") or {}).get("vision"))
        warnings: list[str] = []
        entries: list[dict[str, Any]] = []
        used_model = False
        source = "image"

        if vision_enabled and provider is not None:
            entries, error = self._model_vision(data, mime, provider)
            if error:
                warnings.append(error)
            if entries:
                used_model = True
                source = "vision"
            else:
                warnings.append("视觉模型未能从图片中识别出课表，尝试本地 OCR。")

        raw_text = ""
        if not entries:
            try:
                from ..integrations.ocr import ocr_image_bytes

                raw_text = ocr_image_bytes(data)
            except Exception as exc:
                warnings.append(str(exc))
            if raw_text.strip():
                entries = dedupe_entries(parse_timetable_text(raw_text))
                if entries:
                    source = "ocr"
                elif provider is not None:
                    entries, error = self._model_structure_text(account_id, raw_text, provider)
                    if error:
                        warnings.append(error)
                    entries = dedupe_entries(entries)
                    if entries:
                        used_model = True
                        source = "ocr+model"

        if not entries and provider is not None and not vision_enabled:
            entries, error = self._model_vision(data, mime, provider)
            if error:
                warnings.append(error)
            if entries:
                used_model = True
                source = "vision"
            else:
                warnings.append("当前对话模型未能识别这张图片；如需识图，可在模型设置中为支持视觉的模型开启「视觉识图」。")

        if not entries:
            warnings.append(
                "没有从图片中识别出课程安排。请换一张更清晰、包含星期表头和节次的课表图片，或直接粘贴课表文字。"
            )
        return self._result(
            entries,
            source=source if entries else "image",
            used_model=used_model,
            warnings=warnings,
            raw_text=raw_text,
        )

    def _parse_excel(self, account_id: str, data: bytes) -> dict[str, Any]:
        try:
            import openpyxl
        except Exception as exc:  # pragma: no cover - optional dependency
            raise ValidationFailed("服务器未安装 Excel 解析组件（openpyxl）") from exc
        warnings: list[str] = []
        try:
            workbook = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
        except Exception as exc:
            raise ValidationFailed(f"无法读取 Excel 文件：{exc}") from exc
        entries: list[dict[str, Any]] = []
        table_text_parts: list[str] = []
        try:
            for sheet in workbook.worksheets:
                rows = [
                    ["" if cell is None else str(cell).strip() for cell in row]
                    for row in sheet.iter_rows(values_only=True)
                ]
                rows = [row for row in rows if any(cell for cell in row)]
                if not rows:
                    continue
                table_text_parts.extend("\t".join(row) for row in rows)
                sheet_entries = parse_grid_rows(rows)
                if not sheet_entries:
                    sheet_entries = parse_timetable_text("\n".join("\t".join(row) for row in rows))
                entries.extend(sheet_entries)
        finally:
            try:
                workbook.close()
            except Exception:
                pass

        entries = dedupe_entries(entries)
        used_model = False
        source = "excel"
        if not entries:
            provider = self._chat_provider(account_id)
            if provider is not None:
                entries, error = self._model_structure_text(
                    account_id, "\n".join(table_text_parts)[:12000], provider
                )
                if error:
                    warnings.append(error)
                entries = dedupe_entries(entries)
                if entries:
                    used_model = True
                    source = "excel+model"
        if not entries:
            warnings.append("没有从 Excel 中识别到课程安排；请确认表格包含星期列和课程信息。")
        return self._result(entries, source=source, used_model=used_model, warnings=warnings)


__all__ = ["TimetableImportService", "MAX_IMPORT_BYTES"]
