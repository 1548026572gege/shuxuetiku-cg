"""校本题库：学校与成员，校本题目的归属见 `question.school_id`。

演示环境不区分角色：任何登录用户都能建校、凭邀请码加入学校；
学校创建者视为该库的「管理员」（可导入、可删除校本题），其余成员只能查看。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.learning import User


class School(Base):
    __tablename__ = "school"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64))
    # 8 位大写字母数字邀请码（去掉 0/O/1/I 等易混字符），全局唯一
    invite_code: Mapped[str] = mapped_column(String(8), unique=True, index=True)
    # 创建者（管理员）：账号注销后学校保留，owner 置空
    owner_id: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    owner: Mapped[User | None] = relationship()
    members: Mapped[list[SchoolMember]] = relationship(
        back_populates="school", cascade="all, delete-orphan"
    )


class SchoolMember(Base):
    __tablename__ = "school_member"
    __table_args__ = (UniqueConstraint("school_id", "user_id", name="uq_school_member"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    school_id: Mapped[int] = mapped_column(
        ForeignKey("school.id", ondelete="CASCADE"), index=True
    )
    user_id: Mapped[int] = mapped_column(ForeignKey("user.id", ondelete="CASCADE"))
    role: Mapped[str] = mapped_column(String(16), default="member")  # owner/member
    joined_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    school: Mapped[School] = relationship(back_populates="members")
    user: Mapped[User] = relationship()
