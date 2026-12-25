from fastapi import Header

from app.core.config import settings


def current_user_id(x_user_id: int | None = Header(default=None, alias="X-User-Id")) -> int:
    """接入登录体系前的临时用户识别方式。"""
    return x_user_id or settings.DEMO_USER_ID
