"""作答与判分：选择/填空自动判分、错题自动收录、主观题留待批改、作答历史。"""

from __future__ import annotations


def _submit(client, headers, question_id: int, answer: str | None, **extra):
    payload = {"question_id": question_id, "answer": answer, **extra}
    return client.post("/api/answers", json=payload, headers=headers)


def test_choice_correct_no_wrong_record(client, student_token, auth, make_question):
    question = make_question(question_type=1, answer="D")
    resp = _submit(client, auth(student_token), question.id, "D")
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["is_correct"] is True
    assert body["auto_judged"] is True
    assert body["auto_collected"] is False

    wrong = client.get("/api/wrong-questions", headers=auth(student_token)).json()
    assert all(item["question_id"] != question.id for item in wrong["items"])


def test_choice_wrong_collects_wrong_question(client, student_token, auth, make_question):
    question = make_question(question_type=1, answer="D")
    resp = _submit(client, auth(student_token), question.id, "A")
    assert resp.status_code == 200
    body = resp.json()
    assert body["is_correct"] is False
    assert body["auto_collected"] is True
    # 新错题初始阶段为 0（答对一次才进入下一阶段），并安排 1 天后首次复习
    assert body["review_stage"] == 0
    assert body["next_review_at"]

    wrong = client.get("/api/wrong-questions", headers=auth(student_token)).json()
    assert any(item["question_id"] == question.id for item in wrong["items"])


def test_multi_choice_requires_exact_match(client, student_token, auth, make_question):
    question = make_question(question_type=2, answer="AC")
    partial = _submit(client, auth(student_token), question.id, "A")
    assert partial.status_code == 200
    assert partial.json()["is_correct"] is False

    exact = _submit(client, auth(student_token), question.id, "CA")
    assert exact.status_code == 200
    assert exact.json()["is_correct"] is True


def test_fill_answer_normalized(client, student_token, auth, make_question):
    question = make_question(question_type=3, answer="2")
    resp = _submit(client, auth(student_token), question.id, " $2$ ")
    assert resp.status_code == 200
    assert resp.json()["is_correct"] is True


def test_subjective_answer_pending_grading(client, student_token, auth, make_question):
    question = make_question(question_type=4, answer="参考解答", score=12)
    resp = _submit(client, auth(student_token), question.id, "我的解答过程")
    assert resp.status_code == 200
    body = resp.json()
    # 主观题无法自动判分：is_correct 为空、不打自动判分标记
    assert body["is_correct"] is None
    assert body["auto_judged"] is False
    # 文字作答确实写入了后端，可在教师待批改队列里看到
    assert body["answer"] == "我的解答过程"


def test_subjective_self_assessment_ignored_in_practice(client, student_token, auth, make_question):
    """练习模式下学生自评不再直接给分，解答题统一留待教师批改。"""
    question = make_question(question_type=4, answer="参考解答", score=10)
    body = _submit(client, auth(student_token), question.id, "自评通过的作答", is_correct=True).json()
    assert body["answer"] == "自评通过的作答"
    assert body["is_correct"] is None


def test_empty_objective_answer_rejected(client, student_token, auth, make_question):
    """填空/选择空答案无法判分，接口直接 400 拦截。"""
    fill = make_question(question_type=3, answer="2")
    assert _submit(client, auth(student_token), fill.id, "").status_code == 400
    assert _submit(client, auth(student_token), fill.id, "   ").status_code == 400
    assert _submit(client, auth(student_token), fill.id, "2").status_code == 200


def test_blank_subjective_answer_rejected(client, student_token, auth, make_question):
    """解答题空白作答不进入批改队列：无文字也无图片时 400。"""
    question = make_question(question_type=4, answer="参考解答", score=12)
    assert _submit(client, auth(student_token), question.id, "   ").status_code == 400
    assert _submit(client, auth(student_token), question.id, None).status_code == 400
    # 只有图片也算有作答内容
    with_image = _submit(
        client,
        auth(student_token),
        question.id,
        "",
        image_urls=["/static/uploads/answers/1.jpg"],
    )
    assert with_image.status_code == 200


def test_answer_history_has_max_score(client, student_token, auth, make_question):
    objective = make_question(question_type=1, answer="B")
    subjective = make_question(question_type=4, answer="略", score=15)
    assert _submit(client, auth(student_token), objective.id, "B").status_code == 200
    assert _submit(client, auth(student_token), subjective.id, "解答").status_code == 200

    resp = client.get("/api/answers/history", params={"page_size": 50}, headers=auth(student_token))
    assert resp.status_code == 200
    items = {item["question_id"]: item for item in resp.json()["items"]}
    assert items[objective.id]["max_score"] == 5.0
    assert items[subjective.id]["max_score"] == 15.0
    assert items[subjective.id]["is_correct"] is None


def test_answer_image_url_validated(client, student_token, auth, make_question):
    question = make_question(question_type=4, answer="略", score=10)
    bad = _submit(client, auth(student_token), question.id, "解答", image_urls=["https://evil.example/1.jpg"])
    assert bad.status_code == 400

    too_many = _submit(
        client,
        auth(student_token),
        question.id,
        "解答",
        image_urls=[f"/static/uploads/answers/{index}.jpg" for index in range(4)],
    )
    assert too_many.status_code == 400
