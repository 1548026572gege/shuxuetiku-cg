"""pytest 基础设施：独立临时数据库 + TestClient + 常用夹具。

环境变量必须在导入 `app` 之前设置，`app.core.config` 只读取一次。
"""

from __future__ import annotations

import os
import tempfile
import uuid
from pathlib import Path

_TMP_DIR = Path(tempfile.mkdtemp(prefix="shuxuetiku_tests_"))
os.environ["APP_DATABASE_URL"] = f"sqlite:///{(_TMP_DIR / 'test.db').as_posix()}"
# 测试不灌演示数据，题目由用例自己造，避免与 1.6 万道真实题库耦合
os.environ["APP_SEED_ON_STARTUP"] = "false"
os.environ["APP_SEARCH_BACKEND"] = "fts5"

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import select  # noqa: E402

from app.db.base import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models.learning import User  # noqa: E402
from app.models.question import Question  # noqa: E402

STUDENT = ("pytest_student", "pytest123456")
TEACHER = ("pytest_teacher", "pytest123456")


@pytest.fixture(scope="session")
def client():
    """启动完整应用（含 lifespan：建表、迁移），整个测试会话复用。"""
    with TestClient(app) as test_client:
        yield test_client


def _register_or_login(client: TestClient, username: str, password: str) -> str:
    resp = client.post("/api/auth/register", json={"username": username, "password": password})
    if resp.status_code == 409:
        resp = client.post("/api/auth/login", json={"username": username, "password": password})
    assert resp.status_code == 200, resp.text
    return resp.json()["token"]


@pytest.fixture(scope="session")
def student_token(client) -> str:
    return _register_or_login(client, *STUDENT)


@pytest.fixture(scope="session")
def teacher_token(client) -> str:
    token = _register_or_login(client, *TEACHER)
    # 注册接口只建学生账号，测试教师需要把角色改过来
    with SessionLocal() as session:
        user = session.execute(select(User).where(User.username == TEACHER[0])).scalars().first()
        assert user is not None
        user.role = "teacher"
        session.commit()
    return token


@pytest.fixture()
def auth():
    """把令牌拼成请求头。"""

    def _auth(token: str) -> dict[str, str]:
        return {"Authorization": f"Bearer {token}"}

    return _auth


@pytest.fixture()
def db():
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def make_question(db):
    """按需造题，返回题目对象；code 自动加随机后缀避免唯一索引冲突。"""

    def _make(**kwargs) -> Question:
        kwargs.setdefault("code", f"T-{uuid.uuid4().hex[:10]}")
        kwargs.setdefault("origin", "模拟")
        kwargs.setdefault("stem", "测试题干")
        kwargs.setdefault("answer", "D")
        kwargs.setdefault("question_type", 1)
        kwargs.setdefault("difficulty", 2)
        kwargs.setdefault("status", 2)
        question = Question(**kwargs)
        db.add(question)
        db.commit()
        db.refresh(question)
        return question

    return _make
