"""登录鉴权：注册、重复注册、登录失败与令牌校验。"""

from __future__ import annotations


def test_register_then_me(client):
    resp = client.post("/api/auth/register", json={"username": "case_auth_1", "password": "abc123456"})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["token"]
    assert body["user"]["username"] == "case_auth_1"
    assert body["user"]["role"] == "student"

    me = client.get("/api/auth/me", headers={"Authorization": f"Bearer {body['token']}"})
    assert me.status_code == 200
    assert me.json()["username"] == "case_auth_1"


def test_register_duplicate_conflict(client):
    payload = {"username": "case_auth_dup", "password": "abc123456"}
    assert client.post("/api/auth/register", json=payload).status_code == 200
    assert client.post("/api/auth/register", json=payload).status_code == 409


def test_login_wrong_password(client):
    payload = {"username": "case_auth_login", "password": "right123456"}
    assert client.post("/api/auth/register", json=payload).status_code == 200

    wrong = client.post("/api/auth/login", json={"username": "case_auth_login", "password": "bad"})
    assert wrong.status_code == 401

    ok = client.post("/api/auth/login", json=payload)
    assert ok.status_code == 200
    assert ok.json()["user"]["username"] == "case_auth_login"


def test_me_requires_token(client):
    assert client.get("/api/auth/me").status_code == 401
    # 伪造令牌同样被拒
    assert client.get("/api/auth/me", headers={"Authorization": "Bearer forged.token"}).status_code == 401


def test_student_cannot_see_teacher_only_students(client, student_token, teacher_token, auth):
    assert client.get("/api/grading/students", headers=auth(student_token)).status_code == 403
    assert client.get("/api/grading/students", headers=auth(teacher_token)).status_code == 200


def test_student_cannot_read_teacher_dashboards(client, student_token, teacher_token, auth):
    """批改台、质量看板与数据看板属于教师端能力，学生一律 403。"""
    teacher_only = (
        "/api/grading/pending",
        "/api/grading/summary",
        "/api/quality/overview",
        "/api/analytics/overview",
    )
    for path in teacher_only:
        assert client.get(path, headers=auth(student_token)).status_code == 403, path

    assert client.get("/api/quality/overview", headers=auth(teacher_token)).status_code == 200
    assert client.get("/api/analytics/overview", headers=auth(teacher_token)).status_code == 200
