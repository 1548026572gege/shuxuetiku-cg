from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.question import Question


class User(Base):
    __tablename__ = "user"

    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    nickname: Mapped[str | None] = mapped_column(String(64))
    password_hash: Mapped[str | None] = mapped_column(String(128))
    role: Mapped[str] = mapped_column(String(16), default="student")  # student/teacher/admin
    target_score: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class UserAnswer(Base):
    __tablename__ = "user_answer"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("question.id", ondelete="CASCADE"), index=True)
    answer: Mapped[str | None] = mapped_column(Text)
    # 解答题待人工批改时无对错可言，存 NULL（不能给默认值，否则 None 会被写成 False）
    is_correct: Mapped[bool | None] = mapped_column(Boolean, index=True)
    duration: Mapped[int | None] = mapped_column(Integer)  # 用时（秒）
    mode: Mapped[str] = mapped_column(String(16), default="practice")  # practice/exam/review
    # 整卷作答所属的成绩记录（练习作答为 NULL）
    paper_record_id: Mapped[int | None] = mapped_column(
        ForeignKey("paper_record.id", ondelete="CASCADE"), index=True
    )
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    # 教师人工批改（解答题）：得分、评语、批改人与批改时间
    score: Mapped[float | None] = mapped_column(Float)
    comment: Mapped[str | None] = mapped_column(Text)
    grader_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime)
    # 解答题作答图片（前端压缩后上传，存相对 URL，最多 3 张）
    image_urls: Mapped[list | None] = mapped_column(JSON)

    question: Mapped[Question] = relationship()


class WrongQuestion(Base):
    __tablename__ = "wrong_question"
    __table_args__ = (UniqueConstraint("user_id", "question_id", name="uq_wrong_user_question"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("question.id", ondelete="CASCADE"), index=True)
    reason: Mapped[str | None] = mapped_column(String(32))  # 错因
    retry_count: Mapped[int] = mapped_column(Integer, default=0)
    mastery: Mapped[int] = mapped_column(Integer, default=0)  # 0 未掌握 / 1 复习中 / 2 已掌握
    review_stage: Mapped[int] = mapped_column(Integer, default=0)  # 已答对的复习次数（0—4）
    next_review_at: Mapped[datetime | None] = mapped_column(DateTime)  # 下次复习时间
    last_answered_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    question: Mapped[Question] = relationship()


class Favorite(Base):
    __tablename__ = "favorite"
    __table_args__ = (UniqueConstraint("user_id", "question_id", name="uq_fav_user_question"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    question_id: Mapped[int] = mapped_column(ForeignKey("question.id", ondelete="CASCADE"), index=True)
    note: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    question: Mapped[Question] = relationship()


class StudyPlan(Base):
    __tablename__ = "study_plan"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    title: Mapped[str] = mapped_column(String(128))
    stage: Mapped[str | None] = mapped_column(String(16))
    target_score: Mapped[int | None] = mapped_column(Integer)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    daily_goal: Mapped[int | None] = mapped_column(Integer)  # 每日题量
    progress: Mapped[int] = mapped_column(Integer, default=0)  # 百分比
    status: Mapped[str] = mapped_column(String(16), default="active")
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())


class PaperRecord(Base):
    __tablename__ = "paper_record"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"), index=True)
    year: Mapped[int | None] = mapped_column(Integer)
    paper: Mapped[str | None] = mapped_column(String(64))
    score: Mapped[float | None] = mapped_column(Numeric(5, 1))
    total_score: Mapped[float | None] = mapped_column(Numeric(5, 1))
    duration: Mapped[int | None] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
