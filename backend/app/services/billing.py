"""套餐与按量计费服务：四版套餐、预充值余额、扣费流水与账单。

口径（与《进度跟踪表》第六章一致）：
- 四个版本统一「预充值 + 按量扣费」，不设月费，充多少用多少；
- 学生版 / 教师版 / 测试版挂在个人账户，学校版为校级余额池（演示环境以个人账户模拟）；
- 每次消耗写一条 wallet_ledger 流水，同 (wallet, request_id) 幂等；
- 测试版单价 1 折、不可充值、单日 200 次；余额为 0 时付费功能停用。
"""

from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.billing import Wallet, WalletLedger

MONEY_STEP = Decimal("0.0001")
ZERO = Decimal("0")


def money(value: object) -> Decimal:
    """统一按 4 位小数取整（与 wallet / wallet_ledger 精度一致）。"""
    return Decimal(str(value)).quantize(MONEY_STEP, rounding=ROUND_HALF_UP)


def as_float(value: object) -> float:
    return float(money(value))


class BillingError(Exception):
    """计费异常：带错误码与建议 HTTP 状态码，由接口层转换。"""

    def __init__(self, code: str, message: str, status_code: int = 400) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code


# ---------------------------------------------------------------------------
# 版本与计费项目录
# ---------------------------------------------------------------------------

PLANS: list[dict] = [
    {
        "code": "student",
        "name": "学生版",
        "tagline": "日常做题、看解析与 AI 伴学",
        "gift": "5.00",
        "min_recharge": "10.00",
        "threshold": "5.00",
        "daily_limit": None,
        "sort": 1,
        "features": [
            "题库检索、在线作答与判分免费",
            "错题本、收藏、学习计划免费",
            "AI 解析 / 批改 / 变式按次计费",
            "PDF 与答题卡导出按份计费",
        ],
    },
    {
        "code": "teacher",
        "name": "教师版",
        "tagline": "个人教师：备课、组卷与班级作业",
        "gift": "20.00",
        "min_recharge": "50.00",
        "threshold": "20.00",
        "daily_limit": None,
        "sort": 2,
        "features": [
            "学生版全部能力",
            "班级作业发布与教师人工批改",
            "批量导入入库、双向细目表导出",
            "组卷、答题卡与 PDF 导出",
        ],
    },
    {
        "code": "school",
        "name": "学校版",
        "tagline": "学校 / 机构：校级余额池，成员共享",
        "gift": "0",
        "min_recharge": "1000.00",
        "threshold": "200.00",
        "daily_limit": None,
        "sort": 3,
        "features": [
            "教师版全部能力",
            "校级余额池，成员共享额度",
            "校本题库与成员管理",
            "按成员 / 学科拆分账单",
        ],
    },
    {
        "code": "test",
        "name": "测试版",
        "tagline": "内部验收：单价 1 折，仅验证扣费链路",
        "gift": "5.00",
        "min_recharge": "0",
        "threshold": "1.00",
        "daily_limit": 200,
        "sort": 4,
        "features": [
            "全部计费项按 1 折计价",
            "不可充值、不可开票",
            "单日最多 200 次调用",
            "仅限白名单账号使用",
        ],
    },
]

PLAN_BY_CODE: dict[str, dict] = {plan["code"]: plan for plan in PLANS}

# 计费项：prices 中为空的版本表示未开通
ITEMS: list[dict] = [
    {
        "code": "ai_analysis",
        "name": "AI 分步解析",
        "unit": "次",
        "group": "AI",
        "prices": {"student": "0.30", "teacher": "0.30", "school": "0.30", "test": "0.03"},
    },
    {
        "code": "ai_grade",
        "name": "AI 解答题批改",
        "unit": "份",
        "group": "AI",
        "prices": {"student": "0.50", "teacher": "0.50", "school": "0.50", "test": "0.05"},
    },
    {
        "code": "ai_variant",
        "name": "AI 变式生成",
        "unit": "组",
        "group": "AI",
        "prices": {"student": "0.30", "teacher": "0.30", "school": "0.30", "test": "0.03"},
    },
    {
        "code": "teacher_grade",
        "name": "教师人工批改",
        "unit": "份",
        "group": "教学",
        "prices": {"student": None, "teacher": "0.20", "school": "0.20", "test": "0.02"},
    },
    {
        "code": "assignment_publish",
        "name": "班级作业发布",
        "unit": "份",
        "group": "教学",
        "prices": {"student": None, "teacher": "0.10", "school": "0.10", "test": "0.01"},
    },
    {
        "code": "import_question",
        "name": "批量导入入库",
        "unit": "题",
        "group": "教学",
        "prices": {"student": None, "teacher": "0.01", "school": "0.01", "test": "0.001"},
    },
    {
        "code": "export_pdf",
        "name": "试卷 PDF 导出",
        "unit": "份",
        "group": "导出",
        "prices": {"student": "1.00", "teacher": "1.00", "school": "1.00", "test": "0.10"},
    },
    {
        "code": "export_answer_sheet",
        "name": "答题卡 A3 导出",
        "unit": "份",
        "group": "导出",
        "prices": {"student": "2.00", "teacher": "2.00", "school": "2.00", "test": "0.20"},
    },
    {
        "code": "export_blueprint",
        "name": "双向细目表导出",
        "unit": "份",
        "group": "导出",
        "prices": {"student": None, "teacher": "1.50", "school": "1.50", "test": "0.15"},
    },
    {
        "code": "export_report",
        "name": "学情 / 运营报表导出",
        "unit": "份",
        "group": "导出",
        "prices": {"student": "1.00", "teacher": "1.00", "school": "1.00", "test": "0.10"},
    },
    {
        "code": "storage_overage",
        "name": "作答图片存储超额",
        "unit": "GB·月",
        "group": "存储",
        "prices": {"student": "5.00", "teacher": "5.00", "school": "5.00", "test": "0.50"},
    },
]

ITEM_BY_CODE: dict[str, dict] = {item["code"]: item for item in ITEMS}

ENTRY_LABELS: dict[str, str] = {
    "recharge": "充值",
    "consume": "消费",
    "refund": "退回",
    "adjust": "调整",
}


def plan_public(plan: dict, with_items: bool = True) -> dict:
    data = {
        "code": plan["code"],
        "name": plan["name"],
        "tagline": plan["tagline"],
        "gift": as_float(plan["gift"]),
        "min_recharge": as_float(plan["min_recharge"]),
        "threshold": as_float(plan["threshold"]),
        "daily_limit": plan["daily_limit"],
        "features": list(plan["features"]),
        "sort": plan["sort"],
    }
    if with_items:
        items: list[dict] = []
        for item in ITEMS:
            price = item["prices"].get(plan["code"])
            if price is None:
                continue
            items.append(
                {
                    "code": item["code"],
                    "name": item["name"],
                    "unit": item["unit"],
                    "group": item["group"],
                    "price": as_float(price),
                }
            )
        data["items"] = items
    return data


def plans_payload() -> dict:
    """套餐页数据：四个版本 + 计费项矩阵（各版本单价，null 表示未开通）。"""
    matrix = [
        {
            "code": item["code"],
            "name": item["name"],
            "unit": item["unit"],
            "group": item["group"],
            "prices": {
                code: (as_float(price) if price is not None else None)
                for code, price in item["prices"].items()
            },
        }
        for item in ITEMS
    ]
    return {
        "plans": [plan_public(plan) for plan in PLANS],
        "items": matrix,
    }


# ---------------------------------------------------------------------------
# 账户
# ---------------------------------------------------------------------------


def get_wallet(db: Session, user_id: int) -> Wallet | None:
    return db.execute(
        select(Wallet).where(Wallet.user_id == user_id)
    ).scalars().first()


def get_or_create_wallet(db: Session, user_id: int) -> Wallet:
    """默认开通学生版并赠送体验金；已存在直接返回。"""
    wallet = get_wallet(db, user_id)
    if wallet is not None:
        return wallet

    plan = PLAN_BY_CODE["student"]
    wallet = Wallet(
        owner_type="user",
        user_id=user_id,
        plan_code=plan["code"],
        balance=ZERO,
        frozen=ZERO,
        status="active",
        daily_limit=plan["daily_limit"],
        daily_used=0,
        low_balance_threshold=money(plan["threshold"]),
    )
    db.add(wallet)
    db.flush()

    gift = money(plan["gift"])
    if gift > 0:
        wallet.balance = gift
        db.add(
            WalletLedger(
                wallet_id=wallet.id,
                entry_type="recharge",
                item_code=None,
                quantity=Decimal("1"),
                unit_price=gift,
                amount=gift,
                balance_after=gift,
                request_id=f"gift-{uuid.uuid4().hex}",
                note="开通赠送体验金",
            )
        )
    db.commit()
    db.refresh(wallet)
    return wallet


def _ledger_public(row: WalletLedger) -> dict:
    item = ITEM_BY_CODE.get(row.item_code or "")
    return {
        "id": row.id,
        "entry_type": row.entry_type,
        "entry_label": ENTRY_LABELS.get(row.entry_type, row.entry_type),
        "item_code": row.item_code,
        "item_name": item["name"] if item else None,
        "unit": item["unit"] if item else None,
        "quantity": as_float(row.quantity),
        "unit_price": as_float(row.unit_price),
        "amount": as_float(row.amount),
        "balance_after": as_float(row.balance_after),
        "related_type": row.related_type,
        "related_id": row.related_id,
        "note": row.note,
        "created_at": row.created_at.isoformat(timespec="seconds") if row.created_at else None,
    }


def wallet_payload(db: Session, user_id: int) -> dict:
    wallet = get_or_create_wallet(db, user_id)
    plan = PLAN_BY_CODE.get(wallet.plan_code, PLAN_BY_CODE["student"])
    balance = money(wallet.balance)
    threshold = money(wallet.low_balance_threshold)
    recent = db.execute(
        select(WalletLedger)
        .where(WalletLedger.wallet_id == wallet.id)
        .order_by(WalletLedger.id.desc())
        .limit(5)
    ).scalars().all()
    return {
        "plan": {"code": plan["code"], "name": plan["name"], "tagline": plan["tagline"]},
        "balance": as_float(balance),
        "frozen": as_float(wallet.frozen),
        "available": as_float(balance - money(wallet.frozen)),
        "low_balance": balance <= threshold,
        "threshold": as_float(threshold),
        "min_recharge": as_float(plan["min_recharge"]),
        "rechargeable": plan["code"] != "test",
        "daily_limit": wallet.daily_limit,
        "daily_used": wallet.daily_used,
        "items": plan_public(plan)["items"],
        "recent": [_ledger_public(row) for row in recent],
    }


# ---------------------------------------------------------------------------
# 充值 / 切换版本
# ---------------------------------------------------------------------------


def recharge(db: Session, user_id: int, amount: float) -> dict:
    wallet = get_or_create_wallet(db, user_id)
    if wallet.plan_code == "test":
        raise BillingError("RECHARGE_NOT_ALLOWED", "测试版不可充值")
    value = money(amount)
    if value <= 0:
        raise BillingError("INVALID_AMOUNT", "充值金额必须大于 0")
    wallet.balance = money(wallet.balance + value)
    db.add(
        WalletLedger(
            wallet_id=wallet.id,
            entry_type="recharge",
            item_code=None,
            quantity=Decimal("1"),
            unit_price=value,
            amount=value,
            balance_after=wallet.balance,
            request_id=f"recharge-{uuid.uuid4().hex}",
            operator_id=user_id,
            note="演示环境充值（不产生真实支付）",
        )
    )
    db.commit()
    return wallet_payload(db, user_id)


def change_plan(db: Session, user_id: int, plan_code: str) -> dict:
    plan = PLAN_BY_CODE.get(plan_code.strip())
    if plan is None:
        raise BillingError("INVALID_PLAN", "套餐版本不存在")
    wallet = get_or_create_wallet(db, user_id)
    wallet.plan_code = plan["code"]
    wallet.low_balance_threshold = money(plan["threshold"])
    wallet.daily_limit = plan["daily_limit"]
    wallet.daily_used = 0
    wallet.daily_date = None
    db.commit()
    return wallet_payload(db, user_id)


# ---------------------------------------------------------------------------
# 扣费 / 退回
# ---------------------------------------------------------------------------


def _reset_daily_if_needed(db: Session, wallet: Wallet) -> None:
    today = date.today()
    if wallet.daily_date != today:
        wallet.daily_date = today
        wallet.daily_used = 0
        db.flush()


def charge(
    db: Session,
    user_id: int,
    item_code: str,
    quantity: float = 1,
    *,
    request_id: str | None = None,
    related_type: str | None = None,
    related_id: int | None = None,
    note: str | None = None,
) -> WalletLedger:
    """按当前版本单价扣费并记流水；余额不足 / 版本不支持 / 超日限额时抛 BillingError。"""
    wallet = get_or_create_wallet(db, user_id)
    if wallet.status != "active":
        raise BillingError("WALLET_UNAVAILABLE", "余额账户不可用", 403)

    item = ITEM_BY_CODE.get(item_code)
    if item is None:
        raise BillingError("UNKNOWN_ITEM", f"未知计费项：{item_code}")
    price = item["prices"].get(wallet.plan_code)
    if price is None:
        plan_name = PLAN_BY_CODE.get(wallet.plan_code, {}).get("name", wallet.plan_code)
        raise BillingError(
            "ITEM_NOT_ALLOWED", f"当前版本（{plan_name}）未开通「{item['name']}」", 403
        )

    qty = money(quantity)
    if qty <= 0:
        raise BillingError("INVALID_AMOUNT", "计费数量必须大于 0")

    key = request_id or f"req-{uuid.uuid4().hex}"
    done = db.execute(
        select(WalletLedger).where(
            WalletLedger.wallet_id == wallet.id, WalletLedger.request_id == key
        )
    ).scalars().first()
    if done is not None:
        return done

    amount = money(Decimal(price) * qty)

    if wallet.daily_limit is not None:
        _reset_daily_if_needed(db, wallet)
        if (wallet.daily_used or 0) >= wallet.daily_limit:
            raise BillingError("DAILY_QUOTA_EXCEEDED", "测试额度已用完，请明日再试", 429)
        wallet.daily_used = (wallet.daily_used or 0) + 1

    balance = money(wallet.balance)
    if balance < amount:
        raise BillingError(
            "INSUFFICIENT_BALANCE",
            f"余额不足：需 {as_float(amount):.2f} 元，当前 {as_float(balance):.2f} 元，请先充值",
            402,
        )

    wallet.balance = money(balance - amount)
    row = WalletLedger(
        wallet_id=wallet.id,
        entry_type="consume",
        item_code=item_code,
        quantity=qty,
        unit_price=money(price),
        amount=-amount,
        balance_after=wallet.balance,
        related_type=related_type,
        related_id=related_id,
        request_id=key,
        note=note,
    )
    db.add(row)
    db.commit()
    db.refresh(row)
    return row


def refund(db: Session, ledger: WalletLedger | None, reason: str = "调用失败自动退回") -> None:
    """把一笔消费原额退回（写 refund 流水），幂等。"""
    if ledger is None:
        return
    wallet = db.get(Wallet, ledger.wallet_id)
    if wallet is None:
        return
    key = f"refund-{ledger.id}"
    exists = db.execute(
        select(WalletLedger).where(
            WalletLedger.wallet_id == wallet.id, WalletLedger.request_id == key
        )
    ).scalars().first()
    if exists is not None:
        return
    amount = -money(ledger.amount)
    wallet.balance = money(wallet.balance + amount)
    db.add(
        WalletLedger(
            wallet_id=wallet.id,
            entry_type="refund",
            item_code=ledger.item_code,
            quantity=ledger.quantity,
            unit_price=ledger.unit_price,
            amount=amount,
            balance_after=wallet.balance,
            related_type=ledger.related_type,
            related_id=ledger.related_id,
            request_id=key,
            note=reason,
        )
    )
    db.commit()


# ---------------------------------------------------------------------------
# 流水与账单
# ---------------------------------------------------------------------------

_MONTH_PATTERN = r"^\d{4}-\d{2}$"


def _month_range(month: str | None) -> tuple[datetime, datetime, str]:
    now = datetime.now()
    if not month:
        year, mon = now.year, now.month
    else:
        import re

        if re.match(_MONTH_PATTERN, month) is None:
            raise BillingError("INVALID_MONTH", "月份格式应为 YYYY-MM")
        year, mon = int(month[:4]), int(month[5:7])
        if not 1 <= mon <= 12:
            raise BillingError("INVALID_MONTH", "月份格式应为 YYYY-MM")
    start = datetime(year, mon, 1)
    end = datetime(year + 1, 1, 1) if mon == 12 else datetime(year, mon + 1, 1)
    return start, end, f"{year:04d}-{mon:02d}"


def ledger_page(
    db: Session,
    user_id: int,
    page: int = 1,
    page_size: int = 20,
    item_code: str | None = None,
    month: str | None = None,
) -> dict:
    wallet = get_or_create_wallet(db, user_id)
    page = max(1, page)
    page_size = min(max(1, page_size), 100)
    stmt = select(WalletLedger).where(WalletLedger.wallet_id == wallet.id)
    if item_code:
        stmt = stmt.where(WalletLedger.item_code == item_code)
    if month:
        start, end, _ = _month_range(month)
        stmt = stmt.where(
            WalletLedger.created_at >= start, WalletLedger.created_at < end
        )
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(
        stmt.order_by(WalletLedger.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()
    return {
        "total": int(total),
        "page": page,
        "page_size": page_size,
        "items": [_ledger_public(row) for row in rows],
    }


def statement(db: Session, user_id: int, month: str | None = None) -> dict:
    wallet = get_or_create_wallet(db, user_id)
    start, end, label = _month_range(month)

    totals = dict(
        db.execute(
            select(WalletLedger.entry_type, func.sum(WalletLedger.amount))
            .where(
                WalletLedger.wallet_id == wallet.id,
                WalletLedger.created_at >= start,
                WalletLedger.created_at < end,
            )
            .group_by(WalletLedger.entry_type)
        ).all()
    )
    rows = db.execute(
        select(
            WalletLedger.item_code,
            func.count(WalletLedger.id),
            func.sum(WalletLedger.quantity),
            func.sum(WalletLedger.amount),
        )
        .where(
            WalletLedger.wallet_id == wallet.id,
            WalletLedger.entry_type == "consume",
            WalletLedger.created_at >= start,
            WalletLedger.created_at < end,
        )
        .group_by(WalletLedger.item_code)
        .order_by(func.sum(WalletLedger.amount))
    ).all()
    items = []
    for code, times, quantity, amount in rows:
        item = ITEM_BY_CODE.get(code or "")
        items.append(
            {
                "item_code": code,
                "item_name": item["name"] if item else code,
                "unit": item["unit"] if item else None,
                "times": int(times),
                "quantity": as_float(quantity or 0),
                "amount": as_float(amount or 0),
            }
        )
    consumed = as_float(totals.get("consume") or 0)
    recharged = as_float(totals.get("recharge") or 0)
    refunded = as_float(totals.get("refund") or 0)
    return {
        "month": label,
        "consumed": consumed,
        "recharged": recharged,
        "refunded": refunded,
        "net": round(consumed + recharged + refunded, 4),
        "items": items,
    }
