"""套餐与额度服务（演示实现，不接真实支付）。

- 三档套餐：免费版 / 教师版 / 学校版，额度以「自然月」为周期统计，-1 表示不限；
- 用户同时最多一条 active 订阅，开通新套餐时把旧的置 canceled，取消则直接改状态；
- 读取订阅时顺手把已过期的 active 订阅置为 expired，额度自动回落到免费版。
"""

from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.billing import Plan, Subscription, UsageCounter

# 演示用套餐种子：按 code 幂等 upsert，价格单位为分
PLAN_SEEDS: list[dict] = [
    {
        "code": "free",
        "name": "免费版",
        "price_cents": 0,
        "period_days": 30,
        "features": ["题库检索", "在线作答与判分", "错题本与复习"],
        "quotas": {"ai": 5, "export": 3},
        "sort_order": 1,
    },
    {
        "code": "teacher",
        "name": "教师版",
        "price_cents": 2900,
        "period_days": 30,
        "features": [
            "全部免费功能",
            "AI 批改与解析 200 次/月",
            "LaTeX/PDF 导出 100 次/月",
            "班级作业与批改",
            "质量看板",
        ],
        "quotas": {"ai": 200, "export": 100},
        "sort_order": 2,
    },
    {
        "code": "school",
        "name": "学校版",
        "price_cents": 29900,
        "period_days": 30,
        "features": ["教师版全部功能", "校本题库", "成员管理与批量导入", "额度不限"],
        "quotas": {"ai": -1, "export": -1},
        "sort_order": 3,
    },
]

# 额度项的中文名与展示顺序
FEATURE_LABELS: dict[str, str] = {"ai": "AI 调用", "export": "文档导出"}
QUOTA_FEATURES: tuple[str, ...] = ("ai", "export")


def seed_plans(db: Session) -> None:
    """按 code 幂等写入三档套餐：已存在的更新名称/价格/权益/额度。"""
    for index, seed in enumerate(PLAN_SEEDS, start=1):
        plan = db.execute(
            select(Plan).where(Plan.code == seed["code"])
        ).scalars().first()
        if plan is None:
            plan = Plan(code=seed["code"])
            db.add(plan)
        plan.name = seed["name"]
        plan.price_cents = seed["price_cents"]
        plan.period_days = seed["period_days"]
        plan.features = list(seed["features"])
        plan.quotas = dict(seed["quotas"])
        plan.sort_order = seed.get("sort_order", index)
        plan.active = True
    db.commit()


def _period_start(now: datetime | None = None) -> date:
    """额度统计周期起始日：自然月首日。"""
    current = now or datetime.now()
    return date(current.year, current.month, 1)


def _free_plan(db: Session) -> Plan:
    plan = db.execute(select(Plan).where(Plan.code == "free")).scalars().first()
    if plan is None:
        seed_plans(db)
        plan = db.execute(select(Plan).where(Plan.code == "free")).scalars().first()
    return plan


def _active_subscription(db: Session, user_id: int) -> Subscription | None:
    """取当前生效订阅；已过期的 active 订阅顺手置 expired。"""
    subs = db.execute(
        select(Subscription)
        .where(Subscription.user_id == user_id, Subscription.status == "active")
        .order_by(Subscription.id.desc())
    ).scalars().all()
    now = datetime.now()
    valid: Subscription | None = None
    changed = False
    for sub in subs:
        if sub.expires_at is not None and sub.expires_at <= now:
            sub.status = "expired"
            changed = True
        elif valid is None:
            valid = sub
    if changed:
        db.commit()
    return valid


def current_plan(db: Session, user_id: int) -> Plan:
    """当前生效套餐：无订阅或已过期时返回免费版。"""
    sub = _active_subscription(db, user_id)
    if sub is not None:
        plan = db.get(Plan, sub.plan_id)
        if plan is not None:
            return plan
    return _free_plan(db)


def _limit_of(plan: Plan, feature: str) -> int:
    return int((plan.quotas or {}).get(feature, 0))


def _counter(
    db: Session, user_id: int, feature: str, period_start: date
) -> UsageCounter | None:
    return db.execute(
        select(UsageCounter).where(
            UsageCounter.user_id == user_id,
            UsageCounter.feature == feature,
            UsageCounter.period_start == period_start,
        )
    ).scalars().first()


def ensure_quota(
    db: Session, user_id: int, feature: str
) -> tuple[bool, int, int, Plan]:
    """检查额度：返回 (是否允许, 已用, 上限, 套餐)，limit=-1 视为不限。"""
    plan = current_plan(db, user_id)
    limit = _limit_of(plan, feature)
    counter = _counter(db, user_id, feature, _period_start())
    used = counter.used if counter is not None else 0
    allowed = limit < 0 or used < limit
    return allowed, used, limit, plan


def consume(
    db: Session, user_id: int, feature: str, amount: int = 1
) -> tuple[bool, int, int, Plan]:
    """计次：允许时 used += amount 并 flush；不允许时原样返回供调用方抛 429。"""
    allowed, used, limit, plan = ensure_quota(db, user_id, feature)
    if not allowed:
        return allowed, used, limit, plan
    period_start = _period_start()
    counter = _counter(db, user_id, feature, period_start)
    if counter is None:
        counter = UsageCounter(
            user_id=user_id, feature=feature, period_start=period_start, used=0
        )
        db.add(counter)
    counter.used = (counter.used or 0) + amount
    counter.updated_at = datetime.now()
    db.flush()
    return True, counter.used, limit, plan


def quota_message(feature: str, used: int, limit: int) -> str:
    """超限提示文案，如「本月 AI 调用额度已用完（5/5），请升级套餐」。"""
    label = FEATURE_LABELS.get(feature, feature)
    return f"本月 {label}额度已用完（{used}/{limit}），请升级套餐"


def my_billing(db: Session, user_id: int) -> dict:
    """我的订阅与各额度项用量，供套餐页与 AI 设置页展示。"""
    sub = _active_subscription(db, user_id)
    plan = db.get(Plan, sub.plan_id) if sub is not None else None
    if plan is None:
        plan = _free_plan(db)
    period_start = _period_start()
    quotas: list[dict] = []
    for feature in QUOTA_FEATURES:
        limit = _limit_of(plan, feature)
        counter = _counter(db, user_id, feature, period_start)
        used = counter.used if counter is not None else 0
        quotas.append(
            {
                "feature": feature,
                "label": FEATURE_LABELS[feature],
                "used": used,
                "limit": limit,
                "remaining": -1 if limit < 0 else max(limit - used, 0),
            }
        )
    return {
        "plan": plan,
        "subscription": sub,
        "quotas": quotas,
        "expires_at": sub.expires_at if sub is not None else None,
    }
