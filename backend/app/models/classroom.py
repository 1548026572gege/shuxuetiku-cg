"""班级作业：班级、成员、作业与完成标记。

演示环境不区分角色：任何登录用户都能建班并布置作业，班级创建者视为该班的「老师」，其余成员视为「学生」。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.learning import User
from app.models.paper import Paper


class ClassGroup(Base):
    __tablename__ = "class_group"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    description: Mapped[str | None] = mapped_column(String(255))
    # 8 位大写字母数字邀请码（去掉 0/O/1/I 等易混字符），全局唯一
    invite_code: Mapped[str] = mapped_column(String(8), unique=True, index=True)
    # 创建者（老师）：账号注销后班级保留，owner 置空
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    owner: Mapped[User | None] = relationship()
    members: Mapped[list[ClassMember]] = relationship(
        back_populates="class_group", cascade="all, delete-orphan"
    )
    assignments: Mapped[list[Assignment]] = relationship(
        back_populates="class_group", cascade="all, delete-orphan"
    )


class ClassMember(Base):
    __tablename__ = "class_member"
    __table_args__ = (UniqueConstraint("class_id", "user_id", name="uq_class_member"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(
        ForeignKey("class_group.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(16), default="student")  # owner/student
    joined_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    class_group: Mapped[ClassGroup] = relationship(back_populates="members")
    user: Mapped[User] = relationship()


class Assignment(Base):
    __tablename__ = "assignment"

    id: Mapped[int] = mapped_column(primary_key=True)
    class_id: Mapped[int] = mapped_column(
        ForeignKey("class_group.id", ondelete="CASCADE"), index=True
    )
    # 自建试卷作业指向 paper；真题卷作业不关联自建试卷（存 NULL）
    paper_id: Mapped[int | None] = mapped_column(ForeignKey("paper.id", ondelete="CASCADE"))
    title: Mapped[str] = mapped_column(String(128))
    # custom 自建试卷 / real 真题卷（在线整卷作答）
    kind: Mapped[str] = mapped_column(String(16), default="custom")
    real_year: Mapped[int | None] = mapped_column(Integer)
    real_paper: Mapped[str | None] = mapped_column(String(64))
    due_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_by: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    class_group: Mapped[ClassGroup] = relationship(back_populates="assignments")
    paper: Mapped[Paper] = relationship()
    submissions: Mapped[list[AssignmentSubmission]] = relationship(
        back_populates="assignment", cascade="all, delete-orphan"
    )


class AssignmentSubmission(Base):
    __tablename__ = "assignment_submission"
    __table_args__ = (UniqueConstraint("assignment_id", "user_id", name="uq_assignment_user"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    assignment_id: Mapped[int] = mapped_column(
        ForeignKey("assignment.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    note: Mapped[str | None] = mapped_column(String(255))
    duration: Mapped[int | None] = mapped_column(Integer)  # 用时（分钟）
    submitted_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    assignment: Mapped[Assignment] = relationship(back_populates="submissions")
    user: Mapped[User | None] = relationship()
