"""考点掌握度与薄弱点清单。

统计口径：
- 以题目主考点（`question.primary_kp_id`）归属作答与错题，题型节点（level4）归并到父考点（level3）；
- 作答数只统计有考点归属的题；主观题按得分率 ≥60% 视为正确；
- 薄弱分 = 正确率缺口 × 60（无作答按缺口 100% 计）+ 未掌握错题（最多 5 道）× 8；
- 能力维度按考点的 `literacy` 素养标注汇总，数据不足的维度标为「未测」。
"""

from __future__ import annotations

from sqlalchemy import and_, case, func, or_, select
from sqlalchemy.orm import Session

from app.models.knowledge import KnowledgePoint
from app.models.learning import UserAnswer, WrongQuestion
from app.models.question import Question

# 核心素养六维，与 knowledge_point.literacy 的取值一致
LITERACY_DIMENSIONS = ("数学运算", "逻辑推理", "数学抽象", "直观想象", "数学建模", "数据分析")

# 薄弱分权重：正确率缺口占 60 分，未掌握错题最多计 5 道、每题 8 分
RATE_WEIGHT = 60.0
WRONG_WEIGHT = 8.0
WRONG_CAP = 5


def _load_points(db: Session) -> dict[int, dict]:
    """一次载入全部知识节点（约 256 行），用于归并题型节点、取模块名与素养。"""
    rows = db.execute(
        select(
            KnowledgePoint.id,
            KnowledgePoint.name,
            KnowledgePoint.parent_id,
            KnowledgePoint.level,
            KnowledgePoint.literacy,
        )
    ).all()
    return {
        row.id: {
            "id": row.id,
            "name": row.name,
            "parent_id": row.parent_id,
            "level": row.level,
            "literacy": row.literacy,
        }
        for row in rows
    }


def _resolve_point(points: dict[int, dict], kp_id: int | None) -> dict | None:
    """把题目的主考点归到 level3 考点：level4 题型取父节点，模块/章节无法归属时返回 None。"""
    node = points.get(kp_id) if kp_id is not None else None
    if node is not None and node["level"] == 4:
        node = points.get(node["parent_id"])
    if node is None or node["level"] != 3:
        return None
    return node


def _module_name(points: dict[int, dict], node: dict) -> str | None:
    """沿父链向上找到 level1 模块名。"""
    current: dict | None = node
    seen: set[int] = set()
    while current is not None and current["id"] not in seen:
        if current["level"] == 1:
            return current["name"]
        seen.add(current["id"])
        parent_id = current["parent_id"]
        current = points.get(parent_id) if parent_id is not None else None
    return None


def _answer_counts(db: Session, user_id: int) -> list[tuple[int | None, int, int]]:
    """按题目主考点分组统计作答数与正确数（主观题按得分率 ≥60% 计为正确）。"""
    correct_expr = case(
        (
            or_(
                UserAnswer.is_correct.is_(True),
                and_(
                    UserAnswer.score.is_not(None),
                    Question.score.is_not(None),
                    Question.score > 0,
                    UserAnswer.score >= Question.score * 0.6,
                ),
            ),
            1,
        ),
        else_=0,
    )
    rows = db.execute(
        select(
            Question.primary_kp_id.label("kp_id"),
            func.count(UserAnswer.id).label("attempts"),
            func.sum(correct_expr).label("correct"),
        )
        .join(Question, Question.id == UserAnswer.question_id)
        .where(UserAnswer.user_id == user_id)
        .group_by(Question.primary_kp_id)
    ).all()
    return [(row.kp_id, int(row.attempts or 0), int(row.correct or 0)) for row in rows]


def _wrong_counts(db: Session, user_id: int) -> list[tuple[int | None, int]]:
    """按题目主考点分组统计未掌握（mastery=0）的错题数。"""
    rows = db.execute(
        select(Question.primary_kp_id.label("kp_id"), func.count(WrongQuestion.id).label("total"))
        .join(Question, Question.id == WrongQuestion.question_id)
        .where(WrongQuestion.user_id == user_id, WrongQuestion.mastery == 0)
        .group_by(Question.primary_kp_id)
    ).all()
    return [(row.kp_id, int(row.total or 0)) for row in rows]


def weak_points(db: Session, user_id: int, limit: int = 20) -> list[dict]:
    """按考点汇总正确率与未掌握错题，算薄弱分后降序取前 limit 个。"""
    points = _load_points(db)
    buckets: dict[int, dict] = {}

    def touch(point: dict) -> dict:
        entry = buckets.get(point["id"])
        if entry is None:
            entry = {
                "kp_id": point["id"],
                "kp_name": point["name"],
                "module_name": _module_name(points, point),
                "attempts": 0,
                "correct": 0,
                "wrong_unmastered": 0,
            }
            buckets[point["id"]] = entry
        return entry

    for kp_id, attempts, correct in _answer_counts(db, user_id):
        point = _resolve_point(points, kp_id)
        if point is None:
            continue
        entry = touch(point)
        entry["attempts"] += attempts
        entry["correct"] += correct

    for kp_id, total in _wrong_counts(db, user_id):
        point = _resolve_point(points, kp_id)
        if point is None:
            continue
        touch(point)["wrong_unmastered"] += total

    items: list[dict] = []
    for entry in buckets.values():
        attempts = entry["attempts"]
        # 既没作答又没错题的考点不进清单
        if attempts == 0 and entry["wrong_unmastered"] == 0:
            continue
        rate = round(entry["correct"] / attempts, 3) if attempts else None
        gap = 1 - rate if rate is not None else 1
        weak_score = round(
            gap * RATE_WEIGHT + min(entry["wrong_unmastered"], WRONG_CAP) * WRONG_WEIGHT, 1
        )
        items.append({**entry, "rate": rate, "weak_score": weak_score})

    items.sort(key=lambda item: (-item["weak_score"], -item["attempts"], item["kp_id"]))
    return items[:limit]


def literacy_stats(db: Session, user_id: int) -> list[dict]:
    """按考点素养标注汇总六维能力，无作答的维度也返回（rate 为空、标为「未测」）。"""
    points = _load_points(db)
    buckets: dict[str, dict] = {
        name: {"name": name, "attempts": 0, "correct": 0, "wrong_unmastered": 0}
        for name in LITERACY_DIMENSIONS
    }

    def bucket_of(kp_id: int | None) -> dict | None:
        point = _resolve_point(points, kp_id)
        if point is None:
            return None
        return buckets.get(point["literacy"])

    for kp_id, attempts, correct in _answer_counts(db, user_id):
        bucket = bucket_of(kp_id)
        if bucket is None:
            continue
        bucket["attempts"] += attempts
        bucket["correct"] += correct

    for kp_id, total in _wrong_counts(db, user_id):
        bucket = bucket_of(kp_id)
        if bucket is None:
            continue
        bucket["wrong_unmastered"] += total

    items: list[dict] = []
    for bucket in buckets.values():
        attempts = bucket["attempts"]
        rate = round(bucket["correct"] / attempts, 3) if attempts else None
        if rate is None:
            level = "未测"
        elif rate >= 0.8:
            level = "强"
        elif rate >= 0.6:
            level = "中"
        else:
            level = "弱"
        items.append({**bucket, "rate": rate, "level": level})
    return items
