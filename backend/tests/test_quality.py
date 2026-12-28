"""质量看板：客观题可机判率指标与「答案不可机判」异常清单。"""

from __future__ import annotations

from app.services import quality


def test_issue_kinds_contains_answer_unmachineable():
    """新增的异常类型要登记在 ISSUE_KINDS 里，接口才会放行。"""
    assert "answer_unmachineable" in quality.ISSUE_KINDS


def test_overview_reports_answer_machineable(client, teacher_token, auth, make_question):
    make_question(
        question_type=1,
        answer="B",
        options=[
            {"key": "A", "text": "$1$"},
            {"key": "B", "text": "$2$"},
            {"key": "C", "text": "$3$"},
            {"key": "D", "text": "$4$"},
        ],
    )
    resp = client.get("/api/quality/overview", headers=auth(teacher_token))
    assert resp.status_code == 200
    stats = resp.json()["answer_machineable"]
    assert stats["objective_total"] >= 1
    assert stats["machineable"] + stats["unmachineable"] == stats["objective_total"]
    assert 0 <= stats["ratio"] <= 1


def test_answer_unmachineable_lists_placeholder_fill(client, teacher_token, auth, make_question):
    question = make_question(question_type=3, answer="见解析")
    resp = client.get(
        "/api/quality/issues",
        params={"kind": "answer_unmachineable", "page_size": 100},
        headers=auth(teacher_token),
    )
    assert resp.status_code == 200
    items = resp.json()["items"]
    hit = next((item for item in items if item["code"] == question.code), None)
    assert hit is not None
    assert "占位" in hit["reason"]
