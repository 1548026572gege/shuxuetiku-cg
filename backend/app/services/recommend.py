"""智能推荐与自适应练习（纯规则引擎，不调用外部模型）。

统计口径：
- 基线：取最近 30 条有判定结果的作答算正确率，≥0.75 目标难度 4、≥0.5 目标难度 3、其余 2，无作答按 2；
- 薄弱考点：沿用 `mastery.weak_points` 的薄弱分排序，取前若干个 level3 考点（题型节点归并到父考点）；
- 今日推荐：候选池为薄弱考点子树下、难度在目标 ±1 的题，排除近 7 天该用户答对的题，
  未做过的优先、再按难度接近目标排序，每题给出推荐理由；
- 自适应：难度随上一题对错上下浮动 1 级（夹在 1—5），在指定考点子树内按目标难度优先出题，
  不足时放宽 ±1，排除本次已出过的题与该用户已答对的题。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.models.knowledge import KnowledgePoint
from app.models.learning import UserAnswer
from app.models.question import Question
from app.services.knowledge import get_descendant_ids
from app.services.mastery import weak_points

# 正确率基线窗口：最近作答条数
BASELINE_LIMIT = 30
# 今日推荐排除「近 7 天已答对」的题
RECENT_CORRECT_DAYS = 7
# 单次扫描候选池上限，避免薄弱考点题量过大时全量载入
POOL_LIMIT = 400
# 薄弱考点取前 5 个
WEAK_KP_LIMIT = 5

DIFFICULTY_MIN = 1
DIFFICULTY_MAX = 5


def _clamp(value: int) -> int:
    return max(DIFFICULTY_MIN, min(DIFFICULTY_MAX, value))


def adjust_difficulty(difficulty: int, last_correct: bool | None) -> int:
    """按上一题对错调整目标难度：对 +1、错 −1，未作答保持原难度。"""
    if last_correct is True:
        return _clamp(difficulty + 1)
    if last_correct is False:
        return _clamp(difficulty - 1)
    return _clamp(difficulty)


def user_baseline(db: Session, user_id: int) -> dict:
    """最近 30 条作答的正确率与目标难度。"""
    flags = db.execute(
        select(UserAnswer.is_correct)
        .where(UserAnswer.user_id == user_id, UserAnswer.is_correct.is_not(None))
        .order_by(UserAnswer.id.desc())
        .limit(BASELINE_LIMIT)
    ).scalars().all()
    answered = len(flags)
    correct = sum(1 for flag in flags if flag)
    accuracy = round(correct / answered, 3) if answered else None
    if accuracy is None:
        target = 2
    elif accuracy >= 0.75:
        target = 4
    elif accuracy >= 0.5:
        target = 3
    else:
        target = 2
    return {"accuracy": accuracy, "target_difficulty": target, "answered_recent": answered}


def weak_kp_ids(db: Session, user_id: int, limit: int = WEAK_KP_LIMIT) -> list[tuple[int, str, float | None]]:
    """薄弱分最高的 level3 考点：返回 (考点 ID, 名称, 正确率 0—1，无作答为空)。"""
    rows = weak_points(db, user_id, limit=limit)
    return [(row["kp_id"], row["kp_name"], row["rate"]) for row in rows]


def _point_index(db: Session) -> dict[int, dict]:
    """一次载入知识节点，用于把题型（level4）归并到所属考点（level3）。"""
    rows = db.execute(
        select(KnowledgePoint.id, KnowledgePoint.name, KnowledgePoint.parent_id, KnowledgePoint.level)
    ).all()
    return {
        row.id: {"name": row.name, "parent_id": row.parent_id, "level": row.level}
        for row in rows
    }


def _level3_name(points: dict[int, dict], kp_id: int | None) -> str | None:
    node = points.get(kp_id) if kp_id is not None else None
    if node is not None and node["level"] == 4:
        node = points.get(node["parent_id"])
    if node is None or node["level"] != 3:
        return None
    return node["name"]


def _level3_id(points: dict[int, dict], kp_id: int | None) -> int | None:
    """把题目主考点归到 level3 考点 ID（题型节点取父节点）。"""
    node = points.get(kp_id) if kp_id is not None else None
    if node is None:
        return None
    if node["level"] == 3:
        return kp_id
    if node["level"] == 4:
        parent = points.get(node["parent_id"])
        return node["parent_id"] if parent is not None and parent["level"] == 3 else None
    return None


def _recent_correct_ids(db: Session, user_id: int, days: int = RECENT_CORRECT_DAYS) -> set[int]:
    since = datetime.now() - timedelta(days=days)
    rows = db.execute(
        select(UserAnswer.question_id).where(
            UserAnswer.user_id == user_id,
            UserAnswer.is_correct.is_(True),
            UserAnswer.created_at >= since,
        )
    ).scalars().all()
    return set(rows)


def _correct_ids(db: Session, user_id: int) -> set[int]:
    """该用户历史上答对过的题（自适应练习不再重复出题）。"""
    rows = db.execute(
        select(UserAnswer.question_id).where(
            UserAnswer.user_id == user_id, UserAnswer.is_correct.is_(True)
        )
    ).scalars().all()
    return set(rows)


def _attempted_ids(db: Session, user_id: int) -> set[int]:
    rows = db.execute(
        select(UserAnswer.question_id).where(UserAnswer.user_id == user_id)
    ).scalars().all()
    return set(rows)


def _fetch(
    db: Session,
    kp_ids: list[int] | None,
    low: int,
    high: int,
    exclude: set[int],
) -> list[Question]:
    """按考点子树与难度区间取候选题目（已发布的题）。"""
    stmt = (
        select(Question)
        .where(Question.status == 2, Question.difficulty >= low, Question.difficulty <= high)
        .options(selectinload(Question.primary_kp), selectinload(Question.tags))
        .order_by(Question.id.desc())
        .limit(POOL_LIMIT)
    )
    if kp_ids is not None:
        stmt = stmt.where(Question.primary_kp_id.in_(kp_ids))
    if exclude:
        stmt = stmt.where(Question.id.not_in(exclude))
    return list(db.execute(stmt).scalars().all())


def recommend_questions(db: Session, user_id: int, limit: int = 10) -> tuple[list[dict], dict]:
    """今日推荐：返回 (推荐条目列表, 依据)，条目含 question / reason / kp_name。"""
    baseline = user_baseline(db, user_id)
    target = baseline["target_difficulty"]
    weak = weak_kp_ids(db, user_id, limit=WEAK_KP_LIMIT)
    low, high = _clamp(target - 1), _clamp(target + 1)
    excluded = _recent_correct_ids(db, user_id)
    attempted = _attempted_ids(db, user_id)
    points = _point_index(db)

    # 薄弱考点子树（level3 考点 + 其下 level4 题型）
    scope_ids: list[int] = []
    for kp_id, _name, _rate in weak:
        scope_ids.extend(get_descendant_ids(db, kp_id))
    weak_rates = {kp_id: rate for kp_id, _name, rate in weak}

    # 有薄弱考点时在薄弱考点子树里挑；新用户没有作答数据时退回全库按目标难度挑
    candidates = _fetch(db, scope_ids or None, low, high, excluded)

    def reason_of(question: Question) -> str:
        kp_name = _level3_name(points, question.primary_kp_id)
        kp_id = _level3_id(points, question.primary_kp_id)
        if kp_id is not None and kp_id in weak_rates:
            rate = weak_rates[kp_id]
            detail = f"正确率 {round(rate * 100)}%" if rate is not None else "暂无作答记录"
            return f"薄弱考点：{kp_name}（{detail}）"
        if kp_name:
            return f"同题型巩固：{kp_name}"
        return f"按目标难度 {target} 挑选"

    items = [
        {
            "question": question,
            "reason": reason_of(question),
            "kp_name": _level3_name(points, question.primary_kp_id),
        }
        for question in candidates
    ]
    # 未做过的优先，再按难度接近目标排序，同条件下取题目较新的
    items.sort(
        key=lambda item: (
            1 if item["question"].id in attempted else 0,
            abs(item["question"].difficulty - target),
            -item["question"].id,
        )
    )
    items = items[:limit]

    basis = {
        "accuracy": baseline["accuracy"],
        "target_difficulty": target,
        "answered_recent": baseline["answered_recent"],
        "weak_kps": [{"id": kp_id, "name": name, "rate": rate} for kp_id, name, rate in weak],
    }
    return items, basis


def adaptive_next(
    db: Session,
    user_id: int,
    *,
    kp_id: int | None = None,
    difficulty: int = 2,
    exclude_ids: tuple[int, ...] | list[int] = (),
    last_correct: bool | None = None,
) -> dict | None:
    """自适应下一题：按上一题对错调整难度，在考点子树内出题，无候选返回 None。"""
    target = adjust_difficulty(difficulty, last_correct)
    points = _point_index(db)

    # 未指定考点时用最薄弱考点；仍无（新用户）则不限考点
    auto_scope = kp_id is None
    scope_kp_id = kp_id
    if scope_kp_id is None:
        weak = weak_kp_ids(db, user_id, limit=1)
        scope_kp_id = weak[0][0] if weak else None
    scope_ids = get_descendant_ids(db, scope_kp_id) if scope_kp_id is not None else None

    excluded = set(exclude_ids) | _correct_ids(db, user_id)
    question: Question | None = None
    picked = target

    # 难度优先级：等于目标 → 高一级 → 低一级
    for candidate_difficulty in (target, _clamp(target + 1), _clamp(target - 1)):
        if candidate_difficulty < DIFFICULTY_MIN or candidate_difficulty > DIFFICULTY_MAX:
            continue
        rows = _fetch(db, scope_ids, candidate_difficulty, candidate_difficulty, excluded)
        if rows:
            question = rows[0]
            picked = candidate_difficulty
            break

    if question is None:
        return None

    kp_name = _level3_name(points, question.primary_kp_id)
    prefix = "薄弱考点" if auto_scope else "考点"
    if picked == target:
        reason = f"{prefix}：{kp_name} · 难度 {picked}" if kp_name else f"按目标难度 {picked} 出题"
    else:
        reason = f"目标难度 {target} 暂无可用题目，已放宽到难度 {picked}"
    return {"question": question, "difficulty": picked, "reason": reason}
