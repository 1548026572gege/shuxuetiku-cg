from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.knowledge import KnowledgePoint


class Tag(Base):
    __tablename__ = "tag"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    category: Mapped[str | None] = mapped_column(String(32))

    questions: Mapped[list[Question]] = relationship(secondary="question_tag", back_populates="tags")


class Question(Base):
    __tablename__ = "question"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    # 来源类型：真题 / 母题 / 变式 / 模拟
    origin: Mapped[str] = mapped_column(String(16), default="真题", index=True)

    stem: Mapped[str] = mapped_column(Text)
    options: Mapped[list[dict] | None] = mapped_column(JSON)
    # 结构化几何图形（JSXGraph 数据规范，见 docs/部署文档 8.7）
    geometry: Mapped[dict | None] = mapped_column(JSON)
    # 三维几何图形（Three.js 数据规范，见 docs/部署文档 8.10）
    geometry3d: Mapped[dict | None] = mapped_column(JSON)
    answer: Mapped[str] = mapped_column(Text)
    analysis: Mapped[str | None] = mapped_column(Text)
    board_content: Mapped[str | None] = mapped_column(Text)
    tips: Mapped[str | None] = mapped_column(Text)
    summary: Mapped[str | None] = mapped_column(Text)
    pitfalls: Mapped[str | None] = mapped_column(Text)

    question_type: Mapped[int] = mapped_column(Integer, default=1, index=True)
    difficulty: Mapped[int] = mapped_column(Integer, default=2, index=True)
    year: Mapped[int | None] = mapped_column(Integer, index=True)
    paper: Mapped[str | None] = mapped_column(String(64), index=True)
    region: Mapped[str | None] = mapped_column(String(32))
    source: Mapped[str | None] = mapped_column(String(128))
    stage: Mapped[str | None] = mapped_column(String(16), index=True)
    score: Mapped[Decimal | None] = mapped_column(Numeric(4, 1))
    duration: Mapped[int | None] = mapped_column(Integer)  # 建议用时（秒）
    status: Mapped[int] = mapped_column(Integer, default=2)

    primary_kp_id: Mapped[int | None] = mapped_column(ForeignKey("knowledge_point.id", ondelete="SET NULL"))
    # 所属学校：为空表示公共题库，非空表示该校的私有题目（校本题库）
    school_id: Mapped[int | None] = mapped_column(
        ForeignKey("school.id", ondelete="SET NULL"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now(), onupdate=func.now())

    primary_kp: Mapped[KnowledgePoint | None] = relationship(foreign_keys=[primary_kp_id])
    knowledge_points: Mapped[list[KnowledgePoint]] = relationship(
        secondary="question_kp", back_populates="questions"
    )
    tags: Mapped[list[Tag]] = relationship(secondary="question_tag", back_populates="questions")
    relations_from: Mapped[list[QuestionRelation]] = relationship(
        foreign_keys="QuestionRelation.from_question_id",
        back_populates="from_question",
        cascade="all, delete-orphan",
    )
    relations_to: Mapped[list[QuestionRelation]] = relationship(
        foreign_keys="QuestionRelation.to_question_id",
        back_populates="to_question",
        cascade="all, delete-orphan",
    )


class QuestionFigure(Base):
    """题目配图：由 TikZ 源码预渲染成的 SVG，一题可有多张。"""

    __tablename__ = "question_figure"

    id: Mapped[int] = mapped_column(primary_key=True)
    question_id: Mapped[int] = mapped_column(
        ForeignKey("question.id", ondelete="CASCADE"), index=True
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    url: Mapped[str] = mapped_column(String(255))
    source_path: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class QuestionRelation(Base):
    """母题 — 变式 — 真题之间的关联。"""

    __tablename__ = "question_relation"

    id: Mapped[int] = mapped_column(primary_key=True)
    from_question_id: Mapped[int] = mapped_column(ForeignKey("question.id", ondelete="CASCADE"), index=True)
    to_question_id: Mapped[int] = mapped_column(ForeignKey("question.id", ondelete="CASCADE"), index=True)
    relation_type: Mapped[str] = mapped_column(String(16), default="变式")
    change_point: Mapped[str | None] = mapped_column(String(128))
    note: Mapped[str | None] = mapped_column(Text)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)

    from_question: Mapped[Question] = relationship(foreign_keys=[from_question_id], back_populates="relations_from")
    to_question: Mapped[Question] = relationship(foreign_keys=[to_question_id], back_populates="relations_to")
