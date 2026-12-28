"""整卷模拟与教师批改：交卷判分、批改回写整卷成绩与满分重算。"""

from __future__ import annotations

import pytest
from sqlalchemy import select

from app.db.base import SessionLocal
from app.models.question import Question

YEAR = 2097
PAPER = "pytest 测试卷"


def _headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


@pytest.fixture(scope="module")
def exam_setup(client, student_token):
    """构造一份两客观题 + 一解答题的小卷，并让学生交卷一次。"""
    with SessionLocal() as session:
        existing = session.execute(
            select(Question.id).where(Question.year == YEAR, Question.paper == PAPER)
        ).first()
        if existing is None:
            session.add_all(
                [
                    Question(code="T-EXAM-01", origin="模拟", stem="第一题", answer="D", question_type=1, difficulty=2, status=2, year=YEAR, paper=PAPER),
                    Question(code="T-EXAM-02", origin="模拟", stem="第二题", answer="B", question_type=1, difficulty=2, status=2, year=YEAR, paper=PAPER),
                    Question(code="T-EXAM-03", origin="模拟", stem="第三题", answer="参考解答", question_type=4, difficulty=2, status=2, score=12, year=YEAR, paper=PAPER),
                ]
            )
            session.commit()
        questions = session.execute(
            select(Question).where(Question.year == YEAR, Question.paper == PAPER).order_by(Question.code)
        ).scalars().all()
        ids = {question.code: question.id for question in questions}

    payload = {
        "year": YEAR,
        "paper": PAPER,
        "duration": 1800,
        "answers": [
            {"question_id": ids["T-EXAM-01"], "answer": "D"},  # 对
            {"question_id": ids["T-EXAM-02"], "answer": "A"},  # 错
            {"question_id": ids["T-EXAM-03"], "answer": "我的解答过程"},
        ],
    }
    resp = client.post("/api/exams/submit", json=payload, headers=_headers(student_token))
    assert resp.status_code == 200, resp.text
    return {"result": resp.json(), "ids": ids}


def test_exam_submit_full_score_matches_paper(exam_setup):
    """交卷口径与试卷页一致：满分含解答题，得分只统计已判定的客观题。"""
    body = exam_setup["result"]
    # 满分 = 客观 2×5 + 解答 12 = 22；解答题待批改，已得分只算答对的那道客观题
    assert body["score"] == 5.0
    assert body["total_score"] == 22.0
    assert body["correct_count"] == 1
    assert body["objective_count"] == 2
    assert body["subjective_count"] == 1
    assert body["wrong_collected"] == 1
    assert body["record_id"] > 0


def test_exam_detail_shows_pending_subjective(client, student_token, exam_setup):
    record_id = exam_setup["result"]["record_id"]
    detail = client.get(f"/api/exams/records/{record_id}", headers=_headers(student_token))
    assert detail.status_code == 200
    body = detail.json()
    assert body["objective_count"] == 2
    assert body["correct_count"] == 1
    assert body["pending_count"] == 1
    assert body["graded_count"] == 0
    pending_items = [item for item in body["items"] if item["status"] == "pending"]
    assert len(pending_items) == 1
    assert pending_items[0]["max_score"] == 12.0


def test_grading_writes_back_paper_score(client, student_token, teacher_token, exam_setup):
    record_id = exam_setup["result"]["record_id"]
    detail = client.get(f"/api/exams/records/{record_id}", headers=_headers(student_token)).json()
    answer_id = next(item["answer_id"] for item in detail["items"] if item["status"] == "pending")

    # 分数越界被拒
    out_of_range = client.post(
        f"/api/grading/{answer_id}", json={"score": 13, "comment": "越界"}, headers=_headers(teacher_token)
    )
    assert out_of_range.status_code == 400

    graded = client.post(
        f"/api/grading/{answer_id}", json={"score": 12, "comment": "步骤完整"}, headers=_headers(teacher_token)
    )
    assert graded.status_code == 200, graded.text
    body = graded.json()
    assert body["score"] == 12.0
    assert body["paper_score"] == 17.0  # 客观题 5 + 解答题 12
    assert body["grader_name"]

    # 整卷成绩与满分同步重算（此前出现过 112/70 这类得分超满分的问题）
    detail = client.get(f"/api/exams/records/{record_id}", headers=_headers(student_token)).json()
    assert detail["record"]["score"] == 17.0
    assert detail["record"]["total_score"] == 22.0
    assert detail["graded_count"] == 1
    graded_item = next(item for item in detail["items"] if item["answer_id"] == answer_id)
    assert graded_item["comment"] == "步骤完整"

    # 重复批改被拒
    again = client.post(f"/api/grading/{answer_id}", json={"score": 10}, headers=_headers(teacher_token))
    assert again.status_code == 409


def test_student_cannot_grade(client, student_token, auth, make_question):
    """批改属于教师端能力：学生调用直接 403。"""
    question = make_question(question_type=4, answer="略", score=10)
    submitted = client.post(
        "/api/answers",
        json={"question_id": question.id, "answer": "学生作答"},
        headers=auth(student_token),
    ).json()
    resp = client.post(
        f"/api/grading/{submitted['id']}", json={"score": 10}, headers=auth(student_token)
    )
    assert resp.status_code == 403


def test_grading_requires_login(client, student_token, auth, make_question):
    question = make_question(question_type=4, answer="略", score=10)
    submitted = client.post(
        "/api/answers",
        json={"question_id": question.id, "answer": "未登录批改用"},
        headers=auth(student_token),
    )
    answer_id = submitted.json()["id"]
    assert client.post(f"/api/grading/{answer_id}", json={"score": 1}).status_code == 401


def test_grading_rejects_objective_answer(client, teacher_token, auth, make_question):
    question = make_question(question_type=1, answer="A")
    submitted = client.post(
        "/api/answers",
        json={"question_id": question.id, "answer": "A"},
        headers=auth(teacher_token),
    )
    answer_id = submitted.json()["id"]
    resp = client.post(f"/api/grading/{answer_id}", json={"score": 5}, headers=auth(teacher_token))
    assert resp.status_code == 400


def test_low_score_grading_collects_wrong_question(client, teacher_token, auth, make_question):
    """解答题得分率不足 60% 时，自动收录进该学生错题本。"""
    question = make_question(question_type=4, answer="略", score=10)
    student_answer = client.post(
        "/api/answers",
        json={"question_id": question.id, "answer": "低分作答"},
        headers=auth(teacher_token),
    ).json()
    resp = client.post(
        f"/api/grading/{student_answer['id']}", json={"score": 3}, headers=auth(teacher_token)
    )
    assert resp.status_code == 200
    wrong = client.get("/api/wrong-questions", headers=auth(teacher_token)).json()
    assert any(item["question_id"] == question.id for item in wrong["items"])
