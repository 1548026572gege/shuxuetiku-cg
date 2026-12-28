"""真题卷库与整卷预览：分卷统计与按题型分节。"""

from __future__ import annotations

GROUP_YEAR = 2096
GROUP_PAPER = "pytest 卷库卷"
DETAIL_YEAR = 2094
DETAIL_PAPER = "pytest 预览卷"


def test_paper_group_lists_new_paper(client, make_question):
    make_question(code="T-PAPER-01", question_type=1, answer="A", score=5, year=GROUP_YEAR, paper=GROUP_PAPER)
    make_question(code="T-PAPER-02", question_type=1, answer="B", score=5, year=GROUP_YEAR, paper=GROUP_PAPER)
    make_question(code="T-PAPER-03", question_type=4, answer="略", score=12, year=GROUP_YEAR, paper=GROUP_PAPER)

    resp = client.get("/api/papers", params={"year": GROUP_YEAR})
    assert resp.status_code == 200
    groups = [group for group in resp.json() if group["paper"] == GROUP_PAPER]
    assert len(groups) == 1
    group = groups[0]
    assert group["question_count"] == 3
    assert group["total_score"] == 22.0
    # 这些是造出来的模拟题，不计入真题数
    assert group["real_count"] == 0


def test_real_paper_preview_sections(client, make_question):
    make_question(code="T-DETAIL-01", question_type=1, answer="A", score=5, year=DETAIL_YEAR, paper=DETAIL_PAPER)
    make_question(code="T-DETAIL-02", question_type=1, answer="B", score=5, year=DETAIL_YEAR, paper=DETAIL_PAPER)
    make_question(code="T-DETAIL-03", question_type=4, answer="略", score=12, year=DETAIL_YEAR, paper=DETAIL_PAPER)

    resp = client.get("/api/papers/real", params={"year": DETAIL_YEAR, "paper": DETAIL_PAPER})
    assert resp.status_code == 200
    body = resp.json()
    assert body["year"] == DETAIL_YEAR
    assert body["question_count"] == 3
    assert body["total_score"] == 22.0
    # 客观题在前、解答题在后，按题型分节
    assert [section["question_type"] for section in body["sections"]] == [1, 4]
    assert all(section["has_score"] is True for section in body["sections"])


def test_real_paper_missing_returns_404(client):
    resp = client.get("/api/papers/real", params={"year": 2095, "paper": "不存在的卷"})
    assert resp.status_code == 404
