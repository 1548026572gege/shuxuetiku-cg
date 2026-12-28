import threading
import time
from collections import deque

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import require_user
from app.core.security import create_token, hash_password, verify_password
from app.db.base import get_db
from app.models.learning import User
from app.schemas.auth import AuthResponse, LoginRequest, RegisterRequest, UserOut
from app.schemas.common import Message

router = APIRouter()

# 登录失败限流：同一来源 + 用户名的窗口内失败次数与锁定时长
LOGIN_WINDOW = 5 * 60
LOGIN_MAX_FAILURES = 5
LOGIN_LOCK_SECONDS = 60
_failures: dict[str, deque] = {}
_failures_lock = threading.Lock()


def _login_key(request: Request, username: str) -> str:
    host = request.client.host if request.client else "unknown"
    return f"{host}|{username.strip().lower()}"


def _is_locked(key: str) -> bool:
    now = time.monotonic()
    with _failures_lock:
        stamps = _failures.get(key)
        if not stamps:
            return False
        while stamps and now - stamps[0] > LOGIN_WINDOW:
            stamps.popleft()
        return len(stamps) >= LOGIN_MAX_FAILURES and now - stamps[-1] < LOGIN_LOCK_SECONDS


def _record_failure(key: str) -> None:
    now = time.monotonic()
    with _failures_lock:
        stamps = _failures.setdefault(key, deque())
        stamps.append(now)
        while stamps and now - stamps[0] > LOGIN_WINDOW:
            stamps.popleft()


def _clear_failures(key: str) -> None:
    with _failures_lock:
        _failures.pop(key, None)


def _auth_response(user: User) -> AuthResponse:
    return AuthResponse(token=create_token(user.id), user=UserOut.model_validate(user))


@router.post("/register", response_model=AuthResponse, summary="注册账号")
def register(payload: RegisterRequest, db: Session = Depends(get_db)) -> AuthResponse:
    username = payload.username.strip()
    if db.execute(select(User.id).where(User.username == username)).first() is not None:
        raise HTTPException(status_code=409, detail="用户名已存在")
    user = User(
        username=username,
        nickname=payload.nickname or username,
        password_hash=hash_password(payload.password),
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return _auth_response(user)


@router.post("/login", response_model=AuthResponse, summary="登录")
def login(
    payload: LoginRequest, request: Request, db: Session = Depends(get_db)
) -> AuthResponse:
    key = _login_key(request, payload.username)
    if _is_locked(key):
        raise HTTPException(
            status_code=429,
            detail=f"密码错误次数过多，请 {LOGIN_LOCK_SECONDS} 秒后再试",
        )
    user = db.execute(select(User).where(User.username == payload.username.strip())).scalars().first()
    if user is None or not verify_password(payload.password, user.password_hash):
        _record_failure(key)
        raise HTTPException(status_code=401, detail="用户名或密码错误")
    _clear_failures(key)
    return _auth_response(user)


@router.get("/me", response_model=UserOut, summary="当前登录用户")
def me(user: User = Depends(require_user)) -> UserOut:
    return UserOut.model_validate(user)


@router.post("/logout", response_model=Message, summary="退出登录")
def logout() -> Message:
    # 无状态令牌：服务端不保存会话，前端清除本地令牌即可
    return Message(detail="已退出登录")
