"""按自建试卷生成答题卡版式参数。

答题卡由前端按毫米版面绘制，后端只负责把试卷的题型、题量与分值整理成
一份稳定的结构化参数，避免前端重复推断题号与分值。
"""

from __future__ import annotations

from collections import Counter

from app.models.paper import Paper
from app.schemas.paper import AnswerSheetBlock, AnswerSheetSpec

# 题型编号 → 答题卡板块
BLOCK_BY_TYPE = {1: "single", 2: "multi", 3: "blank"}
SOLVE_TYPES = (4, 5, 6)
DEFAULT_OBJECTIVE_SCORE = {1: 5.0, 2: 5.0, 3: 5.0}
DEFAULT_SOLVE_SCORE = 10.0


def _common_score(items: list, fallback: float) -> tuple[float, bool]:
    """取该板块内出现最多的分值；返回（分值，是否有题目缺分值）。"""
    scores = [float(item.score) for item in items if item.score is not None]
    missing = any(item.score is None for item in items)
    if not scores:
        return fallback, missing
    return Counter(scores).most_common(1)[0][0], missing


def build_answer_sheet(paper: Paper) -> AnswerSheetSpec:
    items = sorted(paper.items, key=lambda item: (item.section_order, item.order_no))

    grouped: dict[str, list] = {"single": [], "multi": [], "blank": [], "solve": []}
    order: list[str] = []
    for item in items:
        block = BLOCK_BY_TYPE.get(item.question_type, "solve")
        grouped[block].append(item)
        if block not in order:
            order.append(block)

    warnings: list[str] = []
    missing_any = False

    single_score, miss = _common_score(grouped["single"], DEFAULT_OBJECTIVE_SCORE[1])
    missing_any |= miss
    multi_score, miss = _common_score(grouped["multi"], DEFAULT_OBJECTIVE_SCORE[2])
    missing_any |= miss
    blank_score, miss = _common_score(grouped["blank"], DEFAULT_OBJECTIVE_SCORE[3])
    missing_any |= miss

    solve_scores = [
        float(item.score) if item.score is not None else DEFAULT_SOLVE_SCORE
        for item in grouped["solve"]
    ]
    if any(item.score is None for item in grouped["solve"]):
        missing_any = True

    if not items:
        warnings.append("试卷没有题目，答题卡为空模板")
    if missing_any:
        warnings.append("部分题目未设置分值，答题卡按默认分值标注")
    total = float(paper.total_score or 0)
    if total <= 0:
        total = (
            len(grouped["single"]) * single_score
            + len(grouped["multi"]) * multi_score
            + len(grouped["blank"]) * blank_score
            + sum(solve_scores)
        )

    return AnswerSheetSpec(
        paper_id=paper.id,
        title=paper.title,
        subtitle=paper.subtitle,
        duration=paper.duration,
        total_score=round(total, 1),
        single=AnswerSheetBlock(count=len(grouped["single"]), score=single_score),
        multi=AnswerSheetBlock(count=len(grouped["multi"]), score=multi_score),
        blank=AnswerSheetBlock(count=len(grouped["blank"]), score=blank_score),
        solve_scores=solve_scores,
        order=order,
        warnings=warnings,
    )
