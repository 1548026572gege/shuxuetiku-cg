"""知识追踪（BKT）的两张表：考点当前状态与每次更新的概率快照。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, Index, Integer, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class KnowledgeState(Base):
    """学生在某个 level3 考点上的当前掌握概率，每个考点一行。"""

    __tablename__ = "knowledge_state"
    __table_args__ = (UniqueConstraint("user_id", "kp_id", name="uq_state_user_kp"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    kp_id: Mapped[int] = mapped_column(
        ForeignKey("knowledge_point.id", ondelete="CASCADE"), index=True
    )
    # BKT 掌握概率（0—1），无作答时取初始值 0.3
    mastery_prob: Mapped[float] = mapped_column(Float, default=0.3)
    attempts: Mapped[int] = mapped_column(Integer, default=0)
    correct: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )


class KnowledgeSnapshot(Base):
    """每次概率更新写一条，供掌握曲线按作答顺序回溯。"""

    __tablename__ = "knowledge_snapshot"
    __table_args__ = (Index("ix_snapshot_user_kp", "user_id", "kp_id"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    kp_id: Mapped[int] = mapped_column(
        ForeignKey("knowledge_point.id", ondelete="CASCADE"), index=True
    )
    prob: Mapped[float] = mapped_column(Float, default=0.3)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
