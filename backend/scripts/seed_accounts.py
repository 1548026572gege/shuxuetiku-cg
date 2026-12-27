"""重建演示账号：学生 / 教师 / 学校三个账号与对应钱包、学校组织，幂等。

用法：
    python scripts/seed_accounts.py            # 已存在则跳过
    python scripts/seed_accounts.py --reset    # 重置密码、角色与余额口径

说明：
    - 账号密码仅用于演示，不要用于生产环境；
    - 学生版赠送 5 元、教师版赠送 20 元、学校版按合同预充（演示记 1000 元）；
    - 学校账号同时创建一个「示范中学」并绑定为 owner。
"""

from __future__ import annotations

import argparse
import random
import string
import sys
import uuid
from decimal import Decimal
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.core.security import hash_password  # noqa: E402
from app.db.base import Base, SessionLocal, engine  # noqa: E402
from app.models.billing import Wallet, WalletLedger  # noqa: E402
from app.models.learning import User  # noqa: E402
from app.models.school import School, SchoolMember  # noqa: E402
from app.services.billing import change_plan, get_or_create_wallet, money  # noqa: E402

# 用户名、密码、昵称、角色、版本、赠送/预充金额（None 表示走套餐默认赠送）
ACCOUNTS = [
    ("student", "student123456", "学生账号", "student", "student", None),
    ("teacher", "teacher123456", "教师账号", "teacher", "teacher", Decimal("20")),
    ("school", "school123456", "学校账号", "admin", "school", Decimal("1000")),
]

SCHOOL_NAME = "示范中学"


def _adjust(db, wallet: Wallet, amount: Decimal, note: str, operator_id: int) -> None:
    """按目标余额写一条调账流水，保证余额与流水可对账。"""
    diff = money(amount - wallet.balance)
    if diff == 0:
        return
    wallet.balance = money(amount)
    db.add(
        WalletLedger(
            wallet_id=wallet.id,
            entry_type="adjust",
            quantity=Decimal("1"),
            unit_price=diff,
            amount=diff,
            balance_after=wallet.balance,
            request_id=f"seed-{uuid.uuid4().hex}",
            operator_id=operator_id,
            note=note,
        )
    )


def _ensure_school(db, owner: User) -> School:
    school = db.execute(select(School).where(School.owner_id == owner.id)).scalars().first()
    if school is None:
        code = "".join(random.choices(string.ascii_uppercase + string.digits, k=8))
        school = School(name=SCHOOL_NAME, invite_code=code, owner_id=owner.id)
        db.add(school)
        db.flush()
        print(f"新建学校：{school.name}（邀请码 {school.invite_code}）")
    member = db.execute(
        select(SchoolMember).where(
            SchoolMember.school_id == school.id, SchoolMember.user_id == owner.id
        )
    ).scalars().first()
    if member is None:
        db.add(SchoolMember(school_id=school.id, user_id=owner.id, role="owner"))
        print("已绑定学校 owner 成员关系")
    return school


def main() -> int:
    parser = argparse.ArgumentParser(description="重建演示账号：学生 / 教师 / 学校")
    parser.add_argument("--reset", action="store_true", help="重置已存在账号的密码、角色与余额")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        for username, password, nickname, role, plan_code, target in ACCOUNTS:
            user = db.execute(select(User).where(User.username == username)).scalars().first()
            if user is None:
                user = User(
                    username=username,
                    nickname=nickname,
                    password_hash=hash_password(password),
                    role=role,
                )
                db.add(user)
                db.flush()
                print(f"新建账号：{username} / {password}（{role}）")
            elif args.reset:
                user.password_hash = hash_password(password)
                user.role = role
                user.nickname = nickname
            else:
                print(f"已存在，跳过：{username}（需要重置加 --reset）")

            get_or_create_wallet(db, user.id)
            change_plan(db, user.id, plan_code)
            wallet = get_or_create_wallet(db, user.id)

            if target is not None:
                note = (
                    "学校版演示预充值（内部记账）"
                    if plan_code == "school"
                    else "教师版开通赠送体验金"
                )
                _adjust(db, wallet, target, note, user.id)

            if username == "school":
                _ensure_school(db, user)

            print(
                f"  → 版本 {wallet.plan_code}，余额 {money(wallet.balance)}，"
                f"低余额阈值 {money(wallet.low_balance_threshold)}"
            )

        db.commit()

        print("\n== 账号汇总 ==")
        for username, password, _nickname, _role, _plan, _target in ACCOUNTS:
            user = db.execute(select(User).where(User.username == username)).scalars().first()
            wallet = get_or_create_wallet(db, user.id)
            print(
                f"{username:8s} {password:15s} role={user.role:8s} "
                f"版本={wallet.plan_code:8s} 余额={money(wallet.balance)}"
            )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
