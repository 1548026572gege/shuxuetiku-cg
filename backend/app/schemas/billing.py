"""套餐与按量计费接口模型：四版套餐、钱包、流水与月度账单。"""

from __future__ import annotations

from pydantic import BaseModel, Field


class PlanItemPrice(BaseModel):
    """某一版本下的计费项单价（元）。"""

    code: str
    name: str
    unit: str
    group: str
    price: float


class WalletPlanOut(BaseModel):
    """套餐版本：赠送额度、最低充值、余额提醒阈值与可用计费项。"""

    code: str
    name: str
    tagline: str
    gift: float
    min_recharge: float
    threshold: float
    # 测试版有单日上限，其他版本为 null
    daily_limit: int | None = None
    features: list[str] = []
    sort: int = 0
    items: list[PlanItemPrice] = []


class PriceMatrixItem(BaseModel):
    """计费项 × 版本单价矩阵，prices 中为 null 表示该版本未开通。"""

    code: str
    name: str
    unit: str
    group: str
    prices: dict[str, float | None] = {}


class PlansOut(BaseModel):
    plans: list[WalletPlanOut]
    items: list[PriceMatrixItem]


class WalletPlanBrief(BaseModel):
    code: str
    name: str
    tagline: str


class WalletLedgerOut(BaseModel):
    id: int
    entry_type: str
    entry_label: str
    item_code: str | None = None
    item_name: str | None = None
    unit: str | None = None
    quantity: float
    unit_price: float
    # 消费为负，充值 / 退回为正
    amount: float
    balance_after: float
    related_type: str | None = None
    related_id: int | None = None
    note: str | None = None
    created_at: str | None = None


class WalletOut(BaseModel):
    plan: WalletPlanBrief
    balance: float
    frozen: float
    available: float
    low_balance: bool
    threshold: float
    min_recharge: float
    # 测试版不可充值
    rechargeable: bool
    daily_limit: int | None = None
    daily_used: int = 0
    items: list[PlanItemPrice] = []
    recent: list[WalletLedgerOut] = []


class LedgerPageOut(BaseModel):
    total: int
    page: int
    page_size: int
    items: list[WalletLedgerOut]


class RechargeIn(BaseModel):
    amount: float = Field(gt=0, le=100000, description="充值金额（元），演示环境不产生真实支付")


class ChangePlanIn(BaseModel):
    plan_code: str = Field(
        min_length=1, max_length=16, description="student / teacher / school / test"
    )


class StatementItemOut(BaseModel):
    item_code: str | None = None
    item_name: str | None = None
    unit: str | None = None
    times: int
    quantity: float
    # 消费金额（负）
    amount: float


class StatementOut(BaseModel):
    month: str
    consumed: float
    recharged: float
    refunded: float
    net: float
    items: list[StatementItemOut] = []
