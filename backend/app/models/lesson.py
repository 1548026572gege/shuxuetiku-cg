from __future__ import annotations

from datetime import datetime

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base


class TopicLesson(Base):
    """专题课程：每个第三级考点一份课程化讲义（考点 → 学习目标/导语/分节讲解/例题/小结）。

    一个考点最多一份课程，`kp_id` 唯一；status 为 draft（草稿）或 published（已发布）。
    """

    __tablename__ = "topic_lesson"

    id: Mapped[int] = mapped_column(primary_key=True)
    kp_id: Mapped[int] = mapped_column(
        ForeignKey("knowledge_point.id", ondelete="CASCADE"), unique=True, index=True
    )
    # 学习目标：换行分条
    objectives: Mapped[str | None] = mapped_column(Text)
    # 导语：为什么学、高考怎么考
    intro: Mapped[str | None] = mapped_column(Text)
    # 分节讲解：[{title, content}]，content 支持 $...$ 公式
    sections: Mapped[list[dict] | None] = mapped_column(JSON)
    # 例题与变式题号（有序，最多各 4 道）
    example_ids: Mapped[list[int] | None] = mapped_column(JSON)
    variant_ids: Mapped[list[int] | None] = mapped_column(JSON)
    # 小结与易错提醒
    summary: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), default="published")
    updated_by: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )
