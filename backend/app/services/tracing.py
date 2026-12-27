"""知识追踪：按 level3 考点维护 BKT 掌握概率、掌握曲线与重建。

算法（BKT 四参数简化版，参数按高考题库的作答场景取经验值）：
- `P_INIT=0.3`：从未作答时的初始掌握概率；
- `SLIP=0.1`：已掌握却答错的概率；
- `GUESS=0.2`：未掌握却答对的概率；
- `TRANSIT=0.15`：每次作答后的学习增益（未掌握 → 掌握）。

单次作答先按观测修正后验：
- 答对：`p_obs = p(1-SLIP) / (p(1-SLIP) + (1-p)GUESS)`；
- 答错：`p_obs = p·SLIP / (p·SLIP + (1-p)(1-GUESS))`；
再叠加学习转移：`p_next = p_obs + (1-p_obs)·TRANSIT`，最后夹在 [0.01, 0.99]。

追踪范围：题目归属的 level3 考点——优先取 `question.primary_kp_id`（题型节点归并到父考点），
无主考点时取 `question.knowledge_points` 第一个节点的 level3 祖先；无法归类的作答不参与追踪。
"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.associations import question_kp
from app.models.knowledge import KnowledgePoint
from app.models.learning import UserAnswer
from app.models.question import Question
from app.models.tracing import KnowledgeSnapshot, KnowledgeState

P_INIT = 0.3
SLIP = 0.1
GUESS = 0.2
TRANSIT = 0.15

PROB_MIN = 0.01
PROB_MAX = 0.99

# 掌握概率分档：作答数为 0 时统一视为「未测」
LEVEL_MASTERED = 0.8
LEVEL_SKILLED = 0.6
LEVEL_STARTED = 0.4


def update(prob: float, correct: bool) -> float:
    """单次作答后的掌握概率：先贝叶斯后验，再叠加学习转移。"""
    if correct:
        p_obs = prob * (1 - SLIP) / (prob * (1 - SLIP) + (1 - prob) * GUESS)
    else:
        p_obs = prob * SLIP / (prob * SLIP + (1 - prob) * (1 - GUESS))
    p_next = p_obs + (1 - p_obs) * TRANSIT
    return min(PROB_MAX, max(PROB_MIN, p_next))


def level_label(prob: float, attempts: int) -> str:
    """按掌握概率分档，供前端着色与计数。"""
    if attempts <= 0:
        return "未测"
    if prob >= LEVEL_MASTERED:
        return "已掌握"
    if prob >= LEVEL_SKILLED:
        return "较熟练"
    if prob >= LEVEL_STARTED:
        return "初步掌握"
    return "薄弱"


def _load_points(db: Session) -> dict[int, dict]:
    """一次载入全部知识节点，用于归并题型节点、取模块与章节名。"""
    rows = db.execute(
        select(
            KnowledgePoint.id,
            KnowledgePoint.name,
            KnowledgePoint.parent_id,
            KnowledgePoint.level,
            KnowledgePoint.sort_order,
        )
    ).all()
    return {
        row.id: {
            "id": row.id,
            "name": row.name,
            "parent_id": row.parent_id,
            "level": row.level,
            "sort_order": row.sort_order,
        }
        for row in rows
    }


def _scope_from_points(points: dict[int, dict], kp_id: int | None) -> int | None:
    """把节点归到 level3 考点：level4 沿父链上溯，模块/章节（level<3）返回 None。"""
    node = points.get(kp_id) if kp_id is not None else None
    seen: set[int] = set()
    while node is not None and node["id"] not in seen:
        seen.add(node["id"])
        if node["level"] == 3:
            return node["id"]
        if node["level"] < 3:
            return None
        node = points.get(node["parent_id"]) if node["parent_id"] is not None else None
    return None


def _module_of(points: dict[int, dict], node: dict) -> dict | None:
    """沿父链向上找到 level1 模块节点。"""
    current: dict | None = node
    seen: set[int] = set()
    while current is not None and current["id"] not in seen:
        if current["level"] == 1:
            return current
        seen.add(current["id"])
        current = points.get(current["parent_id"]) if current["parent_id"] is not None else None
    return None


def resolve_scope_kp(db: Session, question: Question) -> int | None:
    """题目归属的 level3 考点；无主考点时退回多对多关联的第一个节点。"""
    node = db.get(KnowledgePoint, question.primary_kp_id) if question.primary_kp_id else None
    if node is None and question.knowledge_points:
        node = question.knowledge_points[0]
    seen: set[int] = set()
    while node is not None and node.id not in seen:
        seen.add(node.id)
        if node.level == 3:
            return node.id
        if node.level < 3:
            return None
        node = db.get(KnowledgePoint, node.parent_id) if node.parent_id else None
    return None


def _bump(state: KnowledgeState, correct: bool) -> None:
    """累加作答计数并推进掌握概率（不落库，由调用方 flush）。"""
    state.attempts += 1
    state.correct += int(correct)
    state.mastery_prob = update(state.mastery_prob, correct)
    state.updated_at = datetime.now()


def apply_answer(
    db: Session, user_id: int, question: Question, is_correct: bool
) -> KnowledgeState | None:
    """把一次作答并入对应考点的状态，并写一条快照。

    考点无状态时按 `P_INIT` 建行；无法归类的作答直接跳过（返回 None）。
    只 flush 不 commit，事务由调用方统一提交。
    """
    kp_id = resolve_scope_kp(db, question)
    if kp_id is None:
        return None
    state = db.execute(
        select(KnowledgeState).where(
            KnowledgeState.user_id == user_id, KnowledgeState.kp_id == kp_id
        )
    ).scalars().first()
    if state is None:
        state = KnowledgeState(
            user_id=user_id, kp_id=kp_id, mastery_prob=P_INIT, attempts=0, correct=0
        )
        db.add(state)
    _bump(state, is_correct)
    db.add(
        KnowledgeSnapshot(
            user_id=user_id, kp_id=kp_id, prob=state.mastery_prob, created_at=state.updated_at
        )
    )
    db.flush()
    return state


def state_list(db: Session, user_id: int, module_id: int | None = None) -> list[dict]:
    """返回全部 level3 考点的掌握状态（含无作答的考点，按模块—章节—考点排序）。"""
    points = _load_points(db)
    states = {
        state.kp_id: state
        for state in db.execute(
            select(KnowledgeState).where(KnowledgeState.user_id == user_id)
        ).scalars()
    }

    def sort_key(node: dict) -> tuple[int, int, int, int]:
        module = _module_of(points, node)
        chapter = points.get(node["parent_id"]) if node["parent_id"] is not None else None
        return (
            module["sort_order"] if module else 0,
            chapter["sort_order"] if chapter else 0,
            node["sort_order"],
            node["id"],
        )

    items: list[dict] = []
    nodes = sorted((node for node in points.values() if node["level"] == 3), key=sort_key)
    for node in nodes:
        module = _module_of(points, node)
        if module_id is not None and (module is None or module["id"] != module_id):
            continue
        state = states.get(node["id"])
        attempts = state.attempts if state is not None else 0
        correct = state.correct if state is not None else 0
        prob = state.mastery_prob if state is not None else P_INIT
        items.append(
            {
                "kp_id": node["id"],
                "kp_name": node["name"],
                "module_name": module["name"] if module is not None else None,
                "prob": round(prob, 6),
                "attempts": attempts,
                "correct": correct,
                "accuracy": round(correct / attempts, 4) if attempts else None,
                "updated_at": state.updated_at if state is not None else None,
                "level_label": level_label(prob, attempts),
            }
        )
    return items


def module_summary(items: list[dict]) -> list[dict]:
    """按模块汇总平均掌握概率与覆盖考点数（无作答考点按初始值计入）。"""
    groups: dict[str, dict] = {}
    for item in items:
        name = item["module_name"] or "未归类"
        group = groups.setdefault(name, {"module_name": name, "total": 0.0, "kp_count": 0})
        group["total"] += item["prob"]
        group["kp_count"] += 1
    return [
        {
            "module_name": group["module_name"],
            "avg_prob": round(group["total"] / group["kp_count"], 6),
            "kp_count": group["kp_count"],
        }
        for group in groups.values()
        if group["kp_count"]
    ]


def _question_scopes(
    db: Session, points: dict[int, dict], question_ids: set[int]
) -> dict[int, int | None]:
    """批量把题目映射到 level3 考点（主考点优先，缺失时取关联的第一个节点）。"""
    if not question_ids:
        return {}
    primary = dict(
        db.execute(
            select(Question.id, Question.primary_kp_id).where(Question.id.in_(question_ids))
        ).all()
    )
    missing = [question_id for question_id, kp_id in primary.items() if kp_id is None]
    fallback: dict[int, int] = {}
    if missing:
        rows = db.execute(
            select(question_kp.c.question_id, question_kp.c.knowledge_point_id)
            .where(question_kp.c.question_id.in_(missing))
            .order_by(question_kp.c.question_id, question_kp.c.knowledge_point_id)
        ).all()
        for question_id, kp_id in rows:
            fallback.setdefault(question_id, kp_id)
    return {
        question_id: _scope_from_points(points, primary.get(question_id) or fallback.get(question_id))
        for question_id in question_ids
    }


def _history(db: Session, user_id: int) -> list:
    """按时间顺序取出该用户全部已判分的作答（练习/复习/整卷统一）。"""
    return db.execute(
        select(UserAnswer.question_id, UserAnswer.is_correct, UserAnswer.created_at)
        .where(UserAnswer.user_id == user_id, UserAnswer.is_correct.is_not(None))
        .order_by(UserAnswer.created_at, UserAnswer.id)
    ).all()


def curve(db: Session, user_id: int, kp_id: int) -> dict:
    """按该考点的历史作答顺序重放 BKT，返回掌握概率曲线。"""
    points = _load_points(db)
    rows = _history(db, user_id)
    scopes = _question_scopes(db, points, {row.question_id for row in rows})

    prob = P_INIT
    series: list[dict] = []
    correct_count = 0
    for row in rows:
        if scopes.get(row.question_id) != kp_id:
            continue
        is_correct = bool(row.is_correct)
        prob = update(prob, is_correct)
        correct_count += int(is_correct)
        series.append(
            {
                "index": len(series) + 1,
                "date": row.created_at,
                "prob": round(prob, 6),
                "correct": is_correct,
            }
        )
    return {
        "points": series,
        "current": round(prob, 6),
        "attempts": len(series),
        "correct": correct_count,
    }


def bootstrap(db: Session, user_id: int) -> dict:
    """按历史作答重建该用户的全部状态与快照（幂等：先删后算）。

    返回 {"states": 考点数, "snapshots": 快照数}；只 flush 不 commit。
    """
    db.execute(delete(KnowledgeSnapshot).where(KnowledgeSnapshot.user_id == user_id))
    db.execute(delete(KnowledgeState).where(KnowledgeState.user_id == user_id))
    db.flush()

    points = _load_points(db)
    rows = _history(db, user_id)
    scopes = _question_scopes(db, points, {row.question_id for row in rows})

    states: dict[int, KnowledgeState] = {}
    snapshots = 0
    for row in rows:
        kp_id = scopes.get(row.question_id)
        if kp_id is None:
            continue
        state = states.get(kp_id)
        if state is None:
            state = KnowledgeState(
                user_id=user_id, kp_id=kp_id, mastery_prob=P_INIT, attempts=0, correct=0
            )
            db.add(state)
            states[kp_id] = state
        _bump(state, bool(row.is_correct))
        # 快照时间沿用作答时间，曲线与作答顺序一一对应
        db.add(
            KnowledgeSnapshot(
                user_id=user_id, kp_id=kp_id, prob=state.mastery_prob, created_at=row.created_at
            )
        )
        snapshots += 1

    db.flush()
    return {"states": len(states), "snapshots": snapshots}
