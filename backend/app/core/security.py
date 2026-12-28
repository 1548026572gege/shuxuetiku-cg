"""密码散列与访问令牌（仅用标准库）。

- 密码：PBKDF2-HMAC-SHA256，格式 `pbkdf2$迭代次数$盐$摘要`；
- 令牌：`base64url({"uid":…,"exp":…}).HMAC-SHA256 签名`，无状态、可过期；
  生产环境务必通过 `APP_AUTH_SECRET` 设置独立密钥。
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import logging
import secrets
import time

from app.core.config import DEFAULT_AUTH_SECRET, settings

logger = logging.getLogger(__name__)

PBKDF2_ITERATIONS = 120_000

PRODUCTION_ENVS = ("prod", "production")


def check_security_settings() -> None:
    """启动自检：生产环境不允许继续使用默认令牌密钥。

    dev 下只告警，保证本地演示开箱即用；prod 下直接拒绝启动，避免
    「密钥是公开默认值、令牌可被任意伪造」这类静默风险。
    """
    if settings.AUTH_SECRET != DEFAULT_AUTH_SECRET:
        if len(settings.AUTH_SECRET) < 32 and settings.ENV.lower() in PRODUCTION_ENVS:
            raise RuntimeError("APP_AUTH_SECRET 过短：请使用至少 32 位随机串")
        return
    if settings.ENV.lower() in PRODUCTION_ENVS:
        raise RuntimeError(
            "APP_ENV=prod 时不能使用默认 AUTH_SECRET："
            "请在 backend/.env 设置至少 32 位的 APP_AUTH_SECRET 后重启"
        )
    logger.warning(
        "当前使用默认 AUTH_SECRET，仅限本地开发；对外部署请设置 APP_AUTH_SECRET 与 APP_ENV=prod"
    )


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), bytes.fromhex(salt), PBKDF2_ITERATIONS
    ).hex()
    return f"pbkdf2${PBKDF2_ITERATIONS}${salt}${digest}"


def verify_password(password: str, stored: str | None) -> bool:
    if not stored:
        return False
    try:
        scheme, iterations, salt, digest = stored.split("$", 3)
        if scheme != "pbkdf2":
            return False
        calculated = hashlib.pbkdf2_hmac(
            "sha256", password.encode("utf-8"), bytes.fromhex(salt), int(iterations)
        ).hex()
    except (ValueError, TypeError):
        return False
    return hmac.compare_digest(calculated, digest)


def _b64encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def _b64decode(data: str) -> bytes:
    return base64.urlsafe_b64decode(data + "=" * (-len(data) % 4))


def create_token(user_id: int) -> str:
    payload = {"uid": user_id, "exp": int(time.time()) + settings.AUTH_TOKEN_TTL}
    body = _b64encode(json.dumps(payload, separators=(",", ":")).encode("utf-8"))
    signature = hmac.new(settings.AUTH_SECRET.encode("utf-8"), body.encode("ascii"), hashlib.sha256).hexdigest()
    return f"{body}.{signature}"


def decode_token(token: str) -> int | None:
    """返回令牌中的用户 id；无效或过期返回 None。"""
    try:
        body, signature = token.split(".", 1)
        expected = hmac.new(
            settings.AUTH_SECRET.encode("utf-8"), body.encode("ascii"), hashlib.sha256
        ).hexdigest()
        if not hmac.compare_digest(signature, expected):
            return None
        payload = json.loads(_b64decode(body))
        if int(payload.get("exp", 0)) < int(time.time()):
            return None
        return int(payload["uid"])
    except (ValueError, KeyError, TypeError, json.JSONDecodeError):
        return None
