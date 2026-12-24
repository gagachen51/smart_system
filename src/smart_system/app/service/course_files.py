"""Courseware file upload: permission check, parse outside the write tx, then persist."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from ...core.errors import ValidationFailed
from ..integrations.file_parser import MAX_ATTACHMENT_BYTES, parse_attachment


class CourseFileService:
    def __init__(self, ctx: Any) -> None:
        self.ctx = ctx

    def upload(
        self,
        account_id: str,
        course_id: int,
        *,
        filename: str,
        content_type: str,
        data: bytes,
        title: str = "",
        ip: str = "",
    ) -> dict[str, Any]:
        if not data:
            raise ValidationFailed("文件内容为空", rule="BR-14")
        if len(data) > MAX_ATTACHMENT_BYTES:
            raise ValidationFailed("文件超过 50MB 上限", rule="BR-14")
        with self.ctx.engine(write=False) as engine:
            engine.ensure_document_upload_allowed(account_id, course_id)
        clean_name = (filename or "课件").replace("\\", "/").split("/")[-1].strip()[:200] or "课件"
        settings = self.ctx.settings
        try:
            parsed = parse_attachment(
                clean_name,
                data,
                asr_model_dir=getattr(settings, "asr_model_dir", None),
                asr_model=getattr(settings, "asr_model", "small"),
            )
        except ValueError as exc:
            raise ValidationFailed(str(exc), rule="BR-14") from exc
        clean_title = (title or "").strip() or Path(clean_name).stem[:120] or "课件资料"
        with self.ctx.engine(write=True) as engine:
            return engine.create_file_document(
                account_id,
                course_id=course_id,
                title=clean_title[:120],
                filename=clean_name,
                mime=content_type or "application/octet-stream",
                data=data,
                parsed=parsed,
                now=self.ctx.clock.now(),
                ip=ip,
            )


__all__ = ["CourseFileService"]
