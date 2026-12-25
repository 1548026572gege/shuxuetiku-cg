from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, Numeric, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.question import Question


class Paper(Base):
    """自建试卷（组卷结果）。"""

    __tablename__ = "paper"

    id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column(String(128))
    subtitle: Mapped[str | None] = mapped_column(String(160))
    stage: Mapped[str | None] = mapped_column(String(16))
    duration: Mapped[int | None] = mapped_column(Integer)  # 建议时长（分钟）
    total_score: Mapped[Decimal] = mapped_column(Numeric(5, 1), default=0)
    question_count: Mapped[int] = mapped_column(Integer, default=0)
    config: Mapped[dict | None] = mapped_column(JSON)  # 组卷规则留档
    status: Mapped[str] = mapped_column(String(16), default="draft")
    created_by: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    items: Mapped[list[PaperItem]] = relationship(
        back_populates="paper",
        cascade="all, delete-orphan",
        order_by="[PaperItem.section_order, PaperItem.order_no]",
    )


class PaperItem(Base):
    __tablename__ = "paper_item"

    id: Mapped[int] = mapped_column(primary_key=True)
    paper_id: Mapped[int] = mapped_column(ForeignKey("paper.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("question.id", ondelete="CASCADE"), index=True)
    question_type: Mapped[int] = mapped_column(Integer, default=1)
    section_order: Mapped[int] = mapped_column(Integer, default=1)
    order_no: Mapped[int] = mapped_column(Integer, default=1)
    score: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))

    paper: Mapped[Paper] = relationship(back_populates="items")
    question: Mapped[Question] = relationship()
