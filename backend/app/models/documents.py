"""资料表：整份 Document 是审核/驳回/下架的唯一操作粒度。"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, BigIntPK


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        Index("ix_documents_course_status", "course_id", "status"),
        Index("ix_documents_processing_started", "processing_started_at"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), nullable=False, index=True)

    title: Mapped[str] = mapped_column(String(255), nullable=False)
    doc_type: Mapped[str] = mapped_column(String(32), nullable=False)
    chapter: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)

    # SM-01：uploaded / processing / process_failed / pending_review / rejected / published / offline
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="uploaded")
    processing_stage: Mapped[str | None] = mapped_column(String(16), nullable=True)  # parsing / embedding
    failure_stage: Mapped[str | None] = mapped_column(String(16), nullable=True)  # parsing / embedding
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    processing_started_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    processing_finished_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    retry_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    storage_path: Mapped[str] = mapped_column(String(512), nullable=False, default="")
    text_hash: Mapped[str] = mapped_column(String(64), nullable=False, default="")

    uploaded_by: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False, index=True)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    reject_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    offline_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    pending_since: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )
