"""套餐与额度（演示）：套餐定义、用户订阅与按月用量计数。

不接真实支付：开通即生效、取消只改状态；额度按自然月统计，-1 表示不限。
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base


class Plan(Base):
    """套餐档位：价格以分存储，权益与额度用 JSON 存储，便于演示环境调整。"""

    __tablename__ = "plan"

    id: Mapped[int] = mapped_column(primary_key=True)
    # free / teacher / school，seed 按此幂等写入
    code: Mapped[str] = mapped_column(String(32), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(64))
    # 价格（分）：¥29 存 2900，演示环境不产生真实扣费
    price_cents: Mapped[int] = mapped_column(Integer, default=0)
    # 一个订阅周期的天数，月付按 period_days * 月数计算到期时间
    period_days: Mapped[int] = mapped_column(Integer, default=30)
    # 权益文案数组，如 ["题库检索", "错题本与复习"]
    features: Mapped[list[str] | None] = mapped_column(JSON)
    # 额度：{"ai": 5, "export": 3}，-1 表示不限
    quotas: Mapped[dict[str, int] | None] = mapped_column(JSON)
    sort_order: Mapped[int] = mapped_column(Integer, default=0)
    active: Mapped[bool] = mapped_column(Boolean, default=True)


class Subscription(Base):
    """用户订阅：一个用户同时最多一条 active，开通新套餐时旧订阅置 canceled。"""

    __tablename__ = "subscription"

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), index=True
    )
    plan_id: Mapped[int] = mapped_column(ForeignKey("plan.id"))
    # active 生效 / expired 已到期（读取时自动置位）/ canceled 已取消或换档
    status: Mapped[str] = mapped_column(String(16), default="active")
    started_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    expires_at: Mapped[datetime | None] = mapped_column(DateTime)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    plan: Mapped[Plan] = relationship()


class UsageCounter(Base):
    """用量计数：按 (用户, 功能, 周期起始日) 唯一，周期取自然月首日。"""

    __tablename__ = "usage_counter"
    __table_args__ = (
        UniqueConstraint("user_id", "feature", "period_start", name="uq_usage_counter"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), index=True
    )
    # ai / export
    feature: Mapped[str] = mapped_column(String(16))
    period_start: Mapped[date] = mapped_column(Date)
    used: Mapped[int] = mapped_column(Integer, default=0)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )
