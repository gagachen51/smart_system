"""纠错工单表：DT-04 下架时由事务置为 closed。"""

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, BigIntPK


class Correction(Base):
    __tablename__ = "corrections"
    __table_args__ = (
        Index("ix_corrections_status_created", "status", "created_at"),
        Index("ix_corrections_qa", "qa_id"),
    )

    id: Mapped[str] = mapped_column(String(32), primary_key=True)
    qa_id: Mapped[str] = mapped_column(ForeignKey("qa_records.id"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), nullable=False)

    err_type: Mapped[str] = mapped_column(String(16), nullable=False)  # citation/content/wording
    note: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # pending / accepted / rejected / closed
    status: Mapped[str] = mapped_column(String(16), nullable=False, default="pending")

    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[int | None] = mapped_column(ForeignKey("users.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    revised_chunk_ids: Mapped[str | None] = mapped_column(String(255), nullable=True)
    closed_reason: Mapped[str | None] = mapped_column(String(32), nullable=True)

    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now(), nullable=False
    )
