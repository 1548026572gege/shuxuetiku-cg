"""双向细目表：模块 × 题型 的题量/分值分布，以及与组卷规则的覆盖核对。"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.constants import QUESTION_TYPES
from app.models.knowledge import KnowledgePoint
from app.models.paper import Paper
from app.schemas.paper import (
    BlueprintCell,
    BlueprintCheck,
    BlueprintColumn,
    BlueprintItem,
    BlueprintRow,
    PaperBlueprint,
)
from app.services.knowledge import find_node_path


def build_blueprint(db: Session, paper: Paper) -> PaperBlueprint:
    columns = [
        BlueprintColumn(question_type=qtype, label=QUESTION_TYPES.get(qtype, "综合题"))
        for qtype in sorted({item.question_type for item in paper.items})
    ]

    rows: dict[str, BlueprintRow] = {}
    items_out: list[BlueprintItem] = []
    unlinked = 0
    # 记录每道题命中的考点 id（主考点路径 + 全部关联考点），用于规则核对
    question_kp_ids: dict[int, set[int]] = {}
    difficulties: list[int] = []
    years: list[int] = []

    for item in paper.items:
        question = item.question
        path = find_node_path(db, question.primary_kp_id) if question.primary_kp_id else []
        module_name = path[0].name if path else "未标注考点"
        if not path:
            unlinked += 1
        kp_names = [kp.name for kp in question.knowledge_points] or [kp.name for kp in path[-1:]]
        hit_ids = {kp.id for kp in question.knowledge_points} | {kp.id for kp in path}
        question_kp_ids[question.id] = hit_ids
        difficulties.append(question.difficulty)
        if question.year:
            years.append(question.year)

        row = rows.setdefault(
            module_name,
            BlueprintRow(
                module_name=module_name,
                cells=[BlueprintCell(question_type=column.question_type) for column in columns],
            ),
        )
        score = float(item.score or 0)
        cell = next(cell for cell in row.cells if cell.question_type == item.question_type)
        cell.count += 1
        cell.score += score
        row.total_count += 1
        row.total_score += score

        items_out.append(
            BlueprintItem(
                order_no=item.order_no,
                question_id=question.id,
                code=question.code,
                type_label=QUESTION_TYPES.get(item.question_type, "综合题"),
                score=float(item.score) if item.score is not None else None,
                difficulty=question.difficulty,
                module_name=module_name,
                kp_names=kp_names,
            )
        )

    config = paper.config or {}
    checks: list[BlueprintCheck] = []

    for section in config.get("sections") or []:
        qtype = section.get("question_type")
        expected_count = section.get("count", 0)
        actual_count = sum(1 for item in paper.items if item.question_type == qtype)
        checks.append(
            BlueprintCheck(
                name=f"{QUESTION_TYPES.get(qtype, '综合题')}题量",
                expected=f"{expected_count} 题",
                actual=f"{actual_count} 题",
                passed=actual_count == expected_count,
            )
        )

    kp_ids = config.get("kp_ids") or []
    if kp_ids:
        requested = db.execute(
            select(KnowledgePoint.id, KnowledgePoint.name).where(KnowledgePoint.id.in_(kp_ids))
        ).all()
        for kp_id, kp_name in requested:
            hit = sum(1 for ids in question_kp_ids.values() if kp_id in ids)
            checks.append(
                BlueprintCheck(
                    name=f"考点覆盖：{kp_name}",
                    expected="至少 1 题",
                    actual=f"{hit} 题",
                    passed=hit > 0,
                )
            )

    difficulty_min = config.get("difficulty_min")
    difficulty_max = config.get("difficulty_max")
    if difficulty_min is not None or difficulty_max is not None:
        low = difficulty_min or 1
        high = difficulty_max or 5
        in_range = sum(1 for value in difficulties if low <= value <= high)
        checks.append(
            BlueprintCheck(
                name="难度区间",
                expected=f"全部题目难度 {low}—{high}",
                actual=f"{in_range}/{len(difficulties)} 题在区间内",
                passed=in_range == len(difficulties) and bool(difficulties),
            )
        )

    year_from = config.get("year_from")
    year_to = config.get("year_to")
    if (year_from or year_to) and years:
        in_range = sum(
            1 for year in years if (year_from is None or year >= year_from) and (year_to is None or year <= year_to)
        )
        checks.append(
            BlueprintCheck(
                name="年份范围",
                expected=f"{year_from or '…'}—{year_to or '…'}",
                actual=f"{in_range}/{len(years)} 题在范围内",
                passed=in_range == len(years),
            )
        )

    warnings: list[str] = []
    if unlinked:
        warnings.append(f"{unlinked} 道题未标注考点，细目表中归入「未标注考点」")
    if not config:
        warnings.append("该试卷没有保存组卷规则，仅统计实际分布，不做规则核对")

    return PaperBlueprint(
        paper_id=paper.id,
        title=paper.title,
        question_count=paper.question_count,
        total_score=float(paper.total_score or 0),
        columns=columns,
        rows=list(rows.values()),
        items=items_out,
        checks=checks,
        warnings=warnings,
    )
