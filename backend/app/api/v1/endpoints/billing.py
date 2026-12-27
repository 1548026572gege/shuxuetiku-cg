"""套餐与额度接口：套餐列表、我的额度、开通与取消订阅。

演示实现：不接真实支付，提交即开通；取消只把订阅置 canceled，不做退款流程。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_user_id
from app.db.base import get_db
from app.models.billing import Plan, Subscription
from app.schemas.billing import MyBillingOut, PlanOut, SubscribeIn
from app.services.billing import my_billing

router = APIRouter()


def _active_subs(db: Session, user_id: int) -> list[Subscription]:
    return db.execute(
        select(Subscription)
        .where(Subscription.user_id == user_id, Subscription.status == "active")
        .order_by(Subscription.id.desc())
    ).scalars().all()


@router.get("/plans", response_model=list[PlanOut], summary="套餐列表（公开）")
def list_plans(db: Session = Depends(get_db)) -> list[Plan]:
    return db.execute(
        select(Plan).where(Plan.active.is_(True)).order_by(Plan.sort_order, Plan.id)
    ).scalars().all()


@router.get("/me", response_model=MyBillingOut, summary="我的套餐与额度")
def read_my_billing(
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> dict:
    return my_billing(db, user_id)


@router.post("/subscribe", response_model=MyBillingOut, summary="开通套餐（演示：确认即开通）")
def subscribe(
    payload: SubscribeIn,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> dict:
    plan = db.execute(
        select(Plan).where(Plan.code == payload.plan_code.strip())
    ).scalars().first()
    if plan is None or not plan.active:
        raise HTTPException(status_code=400, detail="套餐不存在")
    now = datetime.now()
    # 一个用户同时最多一条 active 订阅：旧的先取消，再按周期天数 * 月数算到期
    for sub in _active_subs(db, user_id):
        sub.status = "canceled"
    db.add(
        Subscription(
            user_id=user_id,
            plan_id=plan.id,
            status="active",
            started_at=now,
            expires_at=now + timedelta(days=plan.period_days * payload.months),
        )
    )
    db.commit()
    return my_billing(db, user_id)


@router.post("/cancel", response_model=MyBillingOut, summary="取消订阅（演示）")
def cancel(
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> dict:
    subs = _active_subs(db, user_id)
    if not subs:
        raise HTTPException(status_code=400, detail="当前没有生效订阅")
    for sub in subs:
        sub.status = "canceled"
    db.commit()
    return my_billing(db, user_id)
