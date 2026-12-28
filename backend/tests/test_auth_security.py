"""登录限流与启动安全自检。"""

from __future__ import annotations

import pytest

from app.core.config import DEFAULT_AUTH_SECRET


def test_login_locked_after_repeated_failures(client):
    """连续 5 次密码错误后，同一来源 + 用户名进入 60 秒锁定。"""
    username = "pytest_bruteforce"
    for _ in range(5):
        resp = client.post(
            "/api/auth/login", json={"username": username, "password": "wrong-password"}
        )
        assert resp.status_code == 401
    resp = client.post(
        "/api/auth/login", json={"username": username, "password": "wrong-password"}
    )
    assert resp.status_code == 429
    assert "秒后再试" in resp.json()["detail"]


def test_login_success_clears_failure_counter(client):
    """登录成功会清空失败计数，之后不会因历史失败被误锁。"""
    username = "pytest_login_reset"
    client.post("/api/auth/register", json={"username": username, "password": "right123456"})
    for _ in range(3):
        client.post("/api/auth/login", json={"username": username, "password": "wrong"})
    ok = client.post("/api/auth/login", json={"username": username, "password": "right123456"})
    assert ok.status_code == 200
    for _ in range(4):
        failed = client.post("/api/auth/login", json={"username": username, "password": "wrong"})
        assert failed.status_code == 401


def test_production_rejects_default_secret(monkeypatch):
    """prod 环境下使用默认密钥必须拒绝启动。"""
    from app.core import security
    from app.core.config import settings

    monkeypatch.setattr(settings, "ENV", "prod")
    monkeypatch.setattr(settings, "AUTH_SECRET", DEFAULT_AUTH_SECRET)
    with pytest.raises(RuntimeError):
        security.check_security_settings()


def test_development_allows_default_secret(monkeypatch):
    """dev 环境下只告警，不影响本地演示启动。"""
    from app.core import security
    from app.core.config import settings

    monkeypatch.setattr(settings, "ENV", "dev")
    monkeypatch.setattr(settings, "AUTH_SECRET", DEFAULT_AUTH_SECRET)
    security.check_security_settings()
