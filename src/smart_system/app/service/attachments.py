"""Chat attachment upload: quota check, parse/transcribe outside a write tx, then persist."""

from __future__ import annotations

from typing import Any

from ...core.errors import ValidationFailed
from ..integrations.file_parser import MAX_ATTACHMENT_BYTES, parse_attachment


class AttachmentService:
    def __init__(self, ctx: Any) -> None:
        self.ctx = ctx

    def upload(
        self,
        account_id: str,
        conversation_id: int,
        *,
        filename: str,
        content_type: str,
        data: bytes,
        ip: str = "",
    ) -> dict[str, Any]:
        # Cheap ownership/quota/size checks before the possibly slow parsing step.
        with self.ctx.engine(write=False) as engine:
            engine.ensure_attachment_quota(
                account_id, conversation_id, len(data or b""), max_bytes=MAX_ATTACHMENT_BYTES
            )
        settings = self.ctx.settings
        try:
            parsed = parse_attachment(
                filename or "附件",
                data,
                asr_model_dir=getattr(settings, "asr_model_dir", None),
                asr_model=getattr(settings, "asr_model", "small"),
            )
        except ValueError as exc:
            raise ValidationFailed(str(exc), rule="ATTACH-01") from exc
        with self.ctx.engine(write=True) as engine:
            return engine.save_attachment(
                account_id,
                conversation_id,
                filename=filename or "附件",
                content_type=content_type or "",
                size=len(data or b""),
                parsed=parsed,
                now=self.ctx.clock.now(),
                ip=ip,
            )


__all__ = ["AttachmentService"]
