"""引用卡片表：保存回答时的来源快照，支持下架后的历史标注。"""

from decimal import Decimal

from sqlalchemy import Boolean, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from .base import Base, BigIntPK


class QaCitation(Base):
    __tablename__ = "qa_citations"
    __table_args__ = (
        Index("ix_citations_qa_no", "qa_id", "no"),
        Index("ix_citations_doc", "doc_id"),
    )

    id: Mapped[int] = mapped_column(BigIntPK, primary_key=True, autoincrement=True)
    qa_id: Mapped[str] = mapped_column(ForeignKey("qa_records.id"), nullable=False)
    no: Mapped[int] = mapped_column(Integer, nullable=False)
    chunk_id: Mapped[str] = mapped_column(ForeignKey("chunks.id"), nullable=False)
    doc_id: Mapped[int] = mapped_column(ForeignKey("documents.id"), nullable=False)

    doc_title_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    chapter_snapshot: Mapped[str] = mapped_column(String(128), nullable=False, default="")
    loc_snapshot: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    snippet: Mapped[str] = mapped_column(Text, nullable=False)
    score: Mapped[Decimal] = mapped_column(Numeric(6, 4), nullable=False)
    offline_snapshot: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
