from __future__ import annotations

from sqlalchemy import ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class KnowledgePoint(Base):
    """知识体系节点：模块(1) — 章节(2) — 考点(3) — 题型(4)。"""

    __tablename__ = "knowledge_point"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), index=True)
    code: Mapped[str | None] = mapped_column(String(32), unique=True)
    parent_id: Mapped[int | None] = mapped_column(ForeignKey("knowledge_point.id", ondelete="CASCADE"), index=True)
    level: Mapped[int] = mapped_column(Integer, default=1, index=True)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    # 考情属性（考点/题型节点使用）
    exam_frequency: Mapped[str | None] = mapped_column(String(16))  # 高频/中频/低频
    literacy: Mapped[str | None] = mapped_column(String(64))  # 核心素养
    difficulty_range: Mapped[str | None] = mapped_column(String(32))
    score_range: Mapped[str | None] = mapped_column(String(32))
    exam_trend: Mapped[str | None] = mapped_column(Text)
    description: Mapped[str | None] = mapped_column(Text)

    parent: Mapped[KnowledgePoint | None] = relationship(
        remote_side="KnowledgePoint.id", back_populates="children"
    )
    children: Mapped[list[KnowledgePoint]] = relationship(
        back_populates="parent", order_by="KnowledgePoint.sort_order", cascade="all, delete-orphan"
    )
    questions: Mapped[list["Question"]] = relationship(  # noqa: F821
        secondary="question_kp", back_populates="knowledge_points"
    )
