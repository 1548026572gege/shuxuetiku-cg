"""重建演示账号：学生 / 教师 / 学校三个账号与对应学校组织，幂等。

用法：
    python scripts/seed_accounts.py            # 已存在则跳过
    python scripts/seed_accounts.py --reset    # 重置密码与角色

说明：
    - 账号密码仅用于演示，不要用于生产环境；
    - 平台为免费版，不涉及套餐、余额与扣费；
    - 学校账号同时创建一个「示范中学」并绑定为 owner。
"""

from __future__ import annotations

import argparse
import random
import string
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.core.security import hash_password  # noqa: E402
from app.db.base import Base, SessionLocal, engine  # noqa: E402
from app.models.learning import User  # noqa: E402
from app.models.school import School, SchoolMember  # noqa: E402

# 用户名、密码、昵称、角色
ACCOUNTS = [
    ("student", "student123456", "学生账号", "student"),
    ("teacher", "teacher123456", "教师账号", "teacher"),
    ("school", "school123456", "学校账号", "admin"),
]

SCHOOL_NAME = "示范中学"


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
    parser.add_argument("--reset", action="store_true", help="重置已存在账号的密码与角色")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        for username, password, nickname, role in ACCOUNTS:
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

            if username == "school":
                _ensure_school(db, user)

        db.commit()

        print("\n== 账号汇总 ==")
        for username, password, _nickname, _role in ACCOUNTS:
            user = db.execute(select(User).where(User.username == username)).scalars().first()
            print(f"{username:8s} {password:15s} role={user.role}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
