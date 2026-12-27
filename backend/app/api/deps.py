from fastapi import Depends, Header, HTTPException
from sqlalchemy.orm import Session

from app.core.security import decode_token
from app.db.base import get_db
from app.models.learning import User


def optional_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User | None:
    """解析 `Authorization: Bearer <token>`；未携带或无效时返回 None。"""
    if not authorization or not authorization.lower().startswith("bearer "):
        return None
    user_id = decode_token(authorization.split(" ", 1)[1].strip())
    if user_id is None:
        return None
    return db.get(User, user_id)


def optional_user_id(user: User | None = Depends(optional_user)) -> int | None:
    return user.id if user else None


def require_user(user: User | None = Depends(optional_user)) -> User:
    if user is None:
        raise HTTPException(status_code=401, detail="请先登录")
    return user


def require_user_id(user: User = Depends(require_user)) -> int:
    return user.id


# 可查看他人成绩与批改记录的角色
TEACHER_ROLES = ("teacher", "admin")


def require_teacher(user: User = Depends(require_user)) -> User:
    """教师/管理员专用接口：学生账号调用返回 403。"""
    if user.role not in TEACHER_ROLES:
        raise HTTPException(status_code=403, detail="仅教师账号可使用该功能")
    return user
