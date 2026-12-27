"""套餐与计费：预充值余额账户（wallet）与扣费流水（wallet_ledger）。

四个版本（学生版 / 教师版 / 学校版 / 测试版）统一「预充值 + 按量扣费」，
不设月费；每次消耗写一条流水，可按计费项、关联对象与日期出账单。

旧的 plan / subscription / usage_counter 为早期月订阅演示，保留表结构不再使用。
"""

from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    JSON,
    Boolean,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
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


class Wallet(Base):
    """余额账户：个人（学生 / 教师 / 测试版）或学校余额池（学校版）。"""

    __tablename__ = "wallet"
    __table_args__ = (
        UniqueConstraint("user_id", name="uq_wallet_user"),
        UniqueConstraint("school_id", name="uq_wallet_school"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    # user / school
    owner_type: Mapped[str] = mapped_column(String(8), default="user")
    user_id: Mapped[int | None] = mapped_column(
        ForeignKey("user.id", ondelete="CASCADE"), nullable=True
    )
    school_id: Mapped[int | None] = mapped_column(
        ForeignKey("school.id", ondelete="CASCADE"), nullable=True
    )
    # student / teacher / school / test
    plan_code: Mapped[str] = mapped_column(String(16), default="student")
    # 余额（元，4 位小数）
    balance: Mapped[Decimal] = mapped_column(Numeric(14, 4), default=0)
    # 进行中请求的预冻结金额
    frozen: Mapped[Decimal] = mapped_column(Numeric(14, 4), default=0)
    # active / frozen / closed
    status: Mapped[str] = mapped_column(String(16), default="active")
    # 测试版单日调用上限，其他版本为空
    daily_limit: Mapped[int | None] = mapped_column(Integer, nullable=True)
    daily_used: Mapped[int] = mapped_column(Integer, default=0)
    daily_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # 余额提醒阈值
    low_balance_threshold: Mapped[Decimal] = mapped_column(Numeric(10, 2), default=5)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime, server_default=func.now(), onupdate=func.now()
    )


class WalletLedger(Base):
    """扣费 / 充值流水：amount = quantity × unit_price，消费为负。"""

    __tablename__ = "wallet_ledger"
    __table_args__ = (
        UniqueConstraint("wallet_id", "request_id", name="uq_wallet_ledger_request"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    wallet_id: Mapped[int] = mapped_column(
        ForeignKey("wallet.id", ondelete="CASCADE"), index=True
    )
    # recharge / consume / refund / adjust
    entry_type: Mapped[str] = mapped_column(String(16))
    # 计费项代码：ai_analysis / export_pdf …
    item_code: Mapped[str | None] = mapped_column(String(32), nullable=True)
    quantity: Mapped[Decimal] = mapped_column(Numeric(12, 3), default=1)
    unit_price: Mapped[Decimal] = mapped_column(Numeric(12, 4), default=0)
    amount: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    balance_after: Mapped[Decimal] = mapped_column(Numeric(14, 4))
    # 关联对象：question / paper / assignment / import_batch …
    related_type: Mapped[str | None] = mapped_column(String(16), nullable=True)
    related_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 幂等键：同一请求只记一条
    request_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    operator_id: Mapped[int | None] = mapped_column(
        ForeignKey("user.id", ondelete="SET NULL"), nullable=True
    )
    note: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())
