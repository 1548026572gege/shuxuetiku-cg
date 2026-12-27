from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class PlanOut(BaseModel):
    """套餐档位：价格（分）、权益文案与额度。"""

    model_config = ConfigDict(from_attributes=True)

    id: int
    code: str
    name: str
    price_cents: int
    period_days: int
    features: list[str] = []
    # {"ai": 5, "export": 3}，-1 表示不限
    quotas: dict[str, int] = {}
    sort_order: int = 0
    active: bool = True


class SubscriptionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    plan_id: int
    status: str
    started_at: datetime | None = None
    expires_at: datetime | None = None
    created_at: datetime | None = None


class QuotaOut(BaseModel):
    feature: str
    label: str
    used: int
    # -1 表示不限
    limit: int
    # 不限时为 -1
    remaining: int


class MyBillingOut(BaseModel):
    plan: PlanOut
    # 免费版无订阅记录时为 null
    subscription: SubscriptionOut | None = None
    quotas: list[QuotaOut]
    expires_at: datetime | None = None


class SubscribeIn(BaseModel):
    plan_code: str = Field(min_length=1, max_length=32, description="free / teacher / school")
    # 开通月数 1—12，到期时间按套餐周期天数 * 月数计算
    months: int = Field(default=1, ge=1, le=12)
