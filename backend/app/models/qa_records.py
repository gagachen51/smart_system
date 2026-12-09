"""问答记录表：回答/拒答/纠错中/关闭，以及 SSE 指标与拒答处置。"""

from datetime import datetime
from typing import Any

from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, JSON, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base


class QaRecord(Base):
    __tablename__ = "qa_records"
    __table_args__ = (
        Index("ix_qa_user_asked", "user_id", "asked_at"),
        Index("ix_qa_course_status", "course_id", "status"),
        Index("ix_qa_course_asked", "course_id", "asked_at"),
        Index("ix_qa_status_disposition", "status", "unanswered_disposition"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)
    course_id: Mapped[int] = mapped_column(ForeignKey("courses.id"), nullable=False)

    question: Mapped[str] = mapped_column(Text, nullable=False)
    rewritten_query: Mapped[str | None] = mapped_column(Text, nullable=True)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)

    # SM-02：submitted / retrieving / answered / refused / correcting / closed
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="submitted")
    source: Mapped[str] = mapped_column(String(16), nullable=False, default="generated")

    asked_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    done_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    first_token_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    retrieval_meta: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    # 拒答记录复用为“未命中清单”：pending / supplemented / out_of_scope
    unanswered_disposition: Mapped[str | None] = mapped_column(String(16), nullable=True)

    deleted: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    favorite: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    revised: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )
