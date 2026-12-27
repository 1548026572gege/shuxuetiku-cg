"""套餐与按量计费接口：套餐矩阵、我的钱包、充值、切换版本、流水与账单。

演示实现：充值不接真实支付；扣费按版本单价从余额扣减并写流水。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.deps import require_user_id
from app.db.base import get_db
from app.schemas.billing import (
    ChangePlanIn,
    LedgerPageOut,
    PlansOut,
    RechargeIn,
    StatementOut,
    WalletOut,
)
from app.services.billing import (
    BillingError,
    change_plan,
    ledger_page,
    plans_payload,
    recharge,
    statement,
    wallet_payload,
)

router = APIRouter()


def _raise(exc: BillingError) -> None:
    raise HTTPException(status_code=exc.status_code, detail=exc.message) from exc


@router.get("/plans", response_model=PlansOut, summary="套餐版本与计费单价（公开）")
def list_plans() -> dict:
    return plans_payload()


@router.get("/me", response_model=WalletOut, summary="我的钱包与当前版本")
def read_wallet(
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> dict:
    return wallet_payload(db, user_id)


@router.post("/recharge", response_model=WalletOut, summary="充值（演示：不产生真实支付）")
def recharge_wallet(
    payload: RechargeIn,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> dict:
    try:
        return recharge(db, user_id, payload.amount)
    except BillingError as exc:
        _raise(exc)


@router.post("/plan", response_model=WalletOut, summary="切换套餐版本")
def switch_plan(
    payload: ChangePlanIn,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> dict:
    try:
        return change_plan(db, user_id, payload.plan_code)
    except BillingError as exc:
        _raise(exc)


@router.get("/ledger", response_model=LedgerPageOut, summary="余额流水（分页）")
def read_ledger(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    item_code: str | None = Query(None, max_length=32),
    month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> dict:
    try:
        return ledger_page(db, user_id, page, page_size, item_code, month)
    except BillingError as exc:
        _raise(exc)


@router.get("/statement", response_model=StatementOut, summary="月度账单（消费 / 充值 / 退回）")
def read_statement(
    month: str | None = Query(None, pattern=r"^\d{4}-\d{2}$"),
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> dict:
    try:
        return statement(db, user_id, month)
    except BillingError as exc:
        _raise(exc)
