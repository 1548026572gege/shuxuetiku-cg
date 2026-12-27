"""专题课程初稿生成：接口与脚本共用同一套生成逻辑。

生成口径：
- 学习目标 3 条：由考点素养（literacy）与考频（exam_frequency）拼成；
- 导语：取考点描述（description）与考情趋势（exam_trend）；
- 分节讲解 3 节：考点定位 / 核心方法 / 常见易错，内容由考点字段与例题解析摘要拼成；
- 例题取该考点子树（含题型）难度 3—4 的真题 2 道，变式取难度 2 的题 2 道。
"""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.knowledge import KnowledgePoint
from app.models.lesson import TopicLesson
from app.models.question import Question
from app.services.knowledge import (
    direct_question_counts,
    find_node_path,
    get_descendant_ids,
)

MAX_PICK = 2


def subtree_question_counts(db: Session) -> dict[int, int]:
    """按子树（自身 + 全部后代）汇总每个知识节点的题量。"""
    rows = db.execute(select(KnowledgePoint.id, KnowledgePoint.parent_id)).all()
    children: dict[int | None, list[int]] = {}
    for node_id, parent_id in rows:
        children.setdefault(parent_id, []).append(node_id)

    direct = direct_question_counts(db)
    totals: dict[int, int] = {}

    def total(node_id: int) -> int:
        if node_id in totals:
            return totals[node_id]
        value = direct.get(node_id, 0)
        for child in children.get(node_id, []):
            value += total(child)
        totals[node_id] = value
        return value

    for node_id, _ in rows:
        total(node_id)
    return totals


def _primary_scope(kp_ids: list[int]):
    """题目范围：主考点落在子树内（例题与考点须一一对应，优先按主考点取题）。"""
    return Question.primary_kp_id.in_(kp_ids)


def _linked_scope(kp_ids: list[int]):
    """兜底范围：主考点未挂到该子树时，按考点多对多挂接取题。"""
    return Question.knowledge_points.any(KnowledgePoint.id.in_(kp_ids))


def pick_questions(
    db: Session, kp_ids: list[int], difficulties: tuple[int, ...], limit: int = MAX_PICK
) -> list[Question]:
    """按难度取题，优先真题与主考点命中的题；不足时放宽难度与挂接方式。"""
    order = (Question.year.desc().nulls_last(), Question.difficulty.desc(), Question.id.asc())
    picked: list[Question] = []
    seen: set[int] = set()

    def extend(stmt) -> None:
        for question in db.execute(stmt.limit(limit - len(picked))).scalars():
            if question.id not in seen:
                seen.add(question.id)
                picked.append(question)

    base = select(Question).where(Question.status == 2)
    # 1) 主考点命中 + 难度匹配，真题优先
    for scope in (_primary_scope(kp_ids), _linked_scope(kp_ids)):
        if len(picked) >= limit:
            break
        for difficulty_filter in (
            Question.difficulty.in_(difficulties),
            Question.difficulty.between(max(1, min(difficulties) - 1), min(5, max(difficulties) + 1)),
        ):
            for origin_filter in (Question.origin == "真题", None):
                if len(picked) >= limit:
                    break
                stmt = base.where(scope, difficulty_filter)
                if origin_filter is not None:
                    stmt = stmt.where(origin_filter)
                if seen:
                    stmt = stmt.where(Question.id.notin_(list(seen)))
                extend(stmt.order_by(*order))
    return picked


def _excerpt(text: str | None, limit: int = 90) -> str:
    """取解析/易错摘要：压平空白并截断，截断处不留下未闭合的 $ 公式。"""
    flat = " ".join((text or "").split())
    if not flat:
        return ""
    if len(flat) > limit:
        flat = flat[:limit].rstrip("，。、；;,:： ") + "…"
    if flat.count("$") % 2 == 1:
        flat = flat[: flat.rindex("$")].rstrip("，。、；;,:： ") + "…"
    return flat


def _objectives(kp: KnowledgePoint) -> str:
    freq = kp.exam_frequency or "中频"
    literacy = kp.literacy or "数学运算"
    difficulty = kp.difficulty_range or "中档"
    return "\n".join(
        [
            f"能识别「{kp.name}」在高考中的常见设问，判断题目是否落在本考点（考频：{freq}）。",
            f"在解题中落实{literacy}：读懂条件、选准方法，把关键步骤写完整。",
            f"能在{difficulty}难度区间内独立完成本考点题目，并自查易错点。",
        ]
    )


def _intro(kp: KnowledgePoint, chapter_name: str) -> str:
    parts: list[str] = []
    if kp.description:
        parts.append(kp.description.strip())
    else:
        parts.append(
            f"「{kp.name}」是「{chapter_name}」一章的基础考点，后续综合题大多要用到它。"
        )
    if kp.exam_trend:
        parts.append(f"考情趋势：{kp.exam_trend.strip()}")
    parts.append("本课程按「考点定位—核心方法—常见易错」三节展开，配例题与变式，建议先做题再看解析。")
    return "\n\n".join(parts)


def _sections(
    kp: KnowledgePoint,
    module_name: str,
    chapter_name: str,
    examples: list[Question],
) -> list[dict]:
    freq = kp.exam_frequency or "中频"
    locate = [
        f"「{kp.name}」位于「{module_name} / {chapter_name}」，考频{freq}，"
        f"常见难度{kp.difficulty_range or '中档'}，主要考查{kp.literacy or '数学运算'}。"
    ]
    if kp.description:
        locate.append(kp.description.strip())
    if examples:
        refs = "、".join(f"{q.code}（{q.year or '近年'}）" for q in examples)
        locate.append(f"本课程例题取自：{refs}。")

    method = ["解题主线：读题定位考点 → 把条件翻译成式子或图形 → 选通性通法 → 回代检验。"]
    for index, question in enumerate(examples, start=1):
        digest = _excerpt(question.analysis or question.summary or question.tips)
        if digest:
            method.append(f"{index}. {question.code}：{digest}")
        else:
            method.append(f"{index}. {question.code}：见题目解析，重点看条件如何转成可计算的式子。")
    if not examples:
        method.append("该考点暂未匹配到合适例题，可先到题库按考点练习，再由教师补充例题。")

    pitfalls = [
        f"- {question.code}：{_excerpt(question.pitfalls or question.tips, 80)}"
        for question in examples
        if (question.pitfalls or question.tips)
    ]
    if not pitfalls:
        pitfalls = [
            "- 忽视题目中的取值范围与定义域限制。",
            "- 只记结论不写过程，步骤分拿不到。",
        ]
    pitfalls.append("- 做完回代检验：答案是否符合题意与实际范围。")

    return [
        {"title": "考点定位", "content": "\n".join(locate)},
        {"title": "核心方法", "content": "\n".join(method)},
        {"title": "常见易错", "content": "\n".join(pitfalls)},
    ]


def _summary(kp: KnowledgePoint) -> str:
    return "\n".join(
        [
            f"本课程要点：{kp.name}的定位、通法与易错。",
            kp.exam_trend or "考试中以中档题为主，先把通性通法练熟，再攻综合题。",
            "建议把卡住的步骤记进错题本，隔天重做一次。",
        ]
    )


def generate_lesson(
    db: Session,
    kp: KnowledgePoint,
    *,
    overwrite: bool = False,
    user_id: int | None = None,
) -> tuple[TopicLesson, bool]:
    """生成并写入课程初稿，返回 (课程, 是否新生成)。

    已有课程且未指定 overwrite 时原样返回，不覆盖人工编辑内容。
    """
    existing = db.scalar(select(TopicLesson).where(TopicLesson.kp_id == kp.id))
    if existing is not None and not overwrite:
        return existing, False

    path = find_node_path(db, kp.id)
    module_name = path[0].name if path else ""
    chapter_name = path[-2].name if len(path) >= 2 else module_name
    kp_ids = get_descendant_ids(db, kp.id)
    examples = pick_questions(db, kp_ids, (3, 4))
    variants = pick_questions(db, kp_ids, (2,))

    lesson = existing or TopicLesson(kp_id=kp.id)
    lesson.objectives = _objectives(kp)
    lesson.intro = _intro(kp, chapter_name)
    lesson.sections = _sections(kp, module_name, chapter_name, examples)
    lesson.example_ids = [q.id for q in examples]
    lesson.variant_ids = [q.id for q in variants]
    lesson.summary = _summary(kp)
    lesson.status = "published"
    lesson.updated_by = user_id
    if existing is None:
        db.add(lesson)
    db.flush()
    return lesson, True
