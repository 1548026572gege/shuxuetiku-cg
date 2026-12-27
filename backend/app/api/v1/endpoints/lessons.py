"""专题课程接口：课程列表（按模块分组）、课程详情、课程保存与初稿生成。

列表与详情公开可读；保存与生成需登录（记录 updated_by）。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_user_id
from app.db.base import get_db
from app.models.knowledge import KnowledgePoint
from app.models.lesson import TopicLesson
from app.models.question import Question, QuestionFigure
from app.schemas.lesson import (
    LessonDetail,
    LessonGroup,
    LessonQuestion,
    LessonSaveOut,
    LessonSection,
    LessonSummary,
    LessonUpdateIn,
    RelatedKP,
)
from app.services.knowledge import find_node_path
from app.services.lesson_gen import generate_lesson, subtree_question_counts

router = APIRouter()


def _question_items(db: Session, ids: list[int]) -> list[LessonQuestion]:
    """按题号顺序取例题/变式，附带答案、解析与配图。"""
    if not ids:
        return []
    rows = (
        db.execute(
            select(Question)
            .where(Question.id.in_(ids))
            .options(selectinload(Question.primary_kp), selectinload(Question.tags))
        )
        .scalars()
        .all()
    )
    by_id = {question.id: question for question in rows}
    figures: dict[int, list[str]] = {}
    if by_id:
        for figure in db.execute(
            select(QuestionFigure)
            .where(QuestionFigure.question_id.in_(list(by_id)))
            .order_by(QuestionFigure.sort_order, QuestionFigure.id)
        ).scalars():
            figures.setdefault(figure.question_id, []).append(figure.url)

    items: list[LessonQuestion] = []
    for question_id in ids:
        question = by_id.get(question_id)
        if question is None:
            continue
        item = LessonQuestion.model_validate(question)
        item.figure_urls = figures.get(question_id, [])
        items.append(item)
    return items


def _lesson_kp_ids(db: Session) -> set[int]:
    return set(db.execute(select(TopicLesson.kp_id)).scalars())


def _build_detail(
    db: Session, kp: KnowledgePoint, lesson: TopicLesson, counts: dict[int, int] | None = None
) -> LessonDetail:
    path = find_node_path(db, kp.id)
    module_name = path[0].name if path else None
    chapter_name = path[-2].name if len(path) >= 2 else None
    if counts is None:
        counts = subtree_question_counts(db)
    with_lesson = _lesson_kp_ids(db)
    siblings = (
        db.execute(
            select(KnowledgePoint)
            .where(KnowledgePoint.parent_id == kp.parent_id, KnowledgePoint.id != kp.id)
            .order_by(KnowledgePoint.sort_order, KnowledgePoint.id)
            .limit(6)
        )
        .scalars()
        .all()
    )
    return LessonDetail(
        kp_id=kp.id,
        kp_name=kp.name,
        module_name=module_name,
        chapter_name=chapter_name,
        exam_frequency=kp.exam_frequency,
        practice_count=counts.get(kp.id, 0),
        objectives=lesson.objectives,
        intro=lesson.intro,
        sections=[LessonSection(**section) for section in (lesson.sections or [])],
        summary=lesson.summary,
        status=lesson.status,
        updated_at=lesson.updated_at,
        examples=_question_items(db, lesson.example_ids or []),
        variants=_question_items(db, lesson.variant_ids or []),
        related_kps=[
            RelatedKP(
                kp_id=node.id,
                kp_name=node.name,
                question_count=counts.get(node.id, 0),
                has_lesson=node.id in with_lesson,
            )
            for node in siblings
        ],
    )


@router.get("", response_model=list[LessonGroup], summary="专题课程列表")
def list_lessons(
    module_id: int | None = Query(None, description="按模块（一级节点）过滤"),
    db: Session = Depends(get_db),
) -> list[LessonGroup]:
    nodes = (
        db.execute(
            select(KnowledgePoint).order_by(
                KnowledgePoint.level, KnowledgePoint.sort_order, KnowledgePoint.id
            )
        )
        .scalars()
        .all()
    )
    by_id = {node.id: node for node in nodes}
    counts = subtree_question_counts(db)
    lessons = {
        lesson.kp_id: lesson.updated_at
        for lesson in db.execute(select(TopicLesson)).scalars()
    }

    groups: dict[int, LessonGroup] = {}
    for node in nodes:
        if node.level != 3 or node.parent_id is None:
            continue
        chapter = by_id.get(node.parent_id)
        if chapter is None or chapter.parent_id is None:
            continue
        module = by_id.get(chapter.parent_id)
        if module is None:
            continue
        if module_id is not None and module.id != module_id:
            continue
        group = groups.get(module.id)
        if group is None:
            group = LessonGroup(module_id=module.id, module_name=module.name, items=[])
            groups[module.id] = group
        group.items.append(
            LessonSummary(
                kp_id=node.id,
                kp_name=node.name,
                module_name=module.name,
                chapter_name=chapter.name,
                question_count=counts.get(node.id, 0),
                exam_frequency=node.exam_frequency,
                has_lesson=node.id in lessons,
                updated_at=lessons.get(node.id),
            )
        )
    # 模块顺序按树里的 sort_order，同模块内保持章节与考点原顺序
    ordered = sorted(groups.values(), key=lambda group: by_id[group.module_id].sort_order)
    return ordered


@router.get("/{kp_id}", response_model=LessonDetail, summary="专题课程详情")
def get_lesson(kp_id: int, db: Session = Depends(get_db)) -> LessonDetail:
    kp = db.get(KnowledgePoint, kp_id)
    lesson = db.scalar(select(TopicLesson).where(TopicLesson.kp_id == kp_id))
    if kp is None or kp.level != 3 or lesson is None:
        raise HTTPException(status_code=404, detail="该考点暂无课程")
    return _build_detail(db, kp, lesson)


@router.put("/{kp_id}", response_model=LessonSaveOut, summary="保存专题课程")
def save_lesson(
    kp_id: int,
    payload: LessonUpdateIn,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> LessonSaveOut:
    kp = db.get(KnowledgePoint, kp_id)
    if kp is None or kp.level != 3:
        raise HTTPException(status_code=400, detail="考点不存在或不是第三级考点")

    lesson = db.scalar(select(TopicLesson).where(TopicLesson.kp_id == kp_id))
    if lesson is None:
        lesson = TopicLesson(kp_id=kp_id, status="published")
        db.add(lesson)

    fields = payload.model_fields_set
    skipped: list[int] = []
    for name in ("objectives", "intro", "summary", "status"):
        if name in fields:
            setattr(lesson, name, getattr(payload, name))
    if "sections" in fields:
        lesson.sections = (
            [section.model_dump() for section in payload.sections]
            if payload.sections is not None
            else None
        )
    for name in ("example_ids", "variant_ids"):
        if name not in fields:
            continue
        ids = getattr(payload, name) or []
        existing = set(
            db.execute(select(Question.id).where(Question.id.in_(ids))).scalars()
        ) if ids else set()
        kept = [question_id for question_id in ids if question_id in existing]
        skipped += [question_id for question_id in ids if question_id not in existing]
        setattr(lesson, name, kept)

    lesson.updated_by = user_id
    db.commit()
    db.refresh(lesson)
    detail = _build_detail(db, kp, lesson)
    return LessonSaveOut(**detail.model_dump(), skipped_ids=skipped)


@router.post("/{kp_id}/generate", response_model=LessonDetail, summary="生成专题课程初稿")
def generate(
    kp_id: int,
    overwrite: bool = Query(False, description="已有课程时是否覆盖初稿"),
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> LessonDetail:
    kp = db.get(KnowledgePoint, kp_id)
    if kp is None or kp.level != 3:
        raise HTTPException(status_code=400, detail="考点不存在或不是第三级考点")
    lesson, _created = generate_lesson(db, kp, overwrite=overwrite, user_id=user_id)
    db.commit()
    db.refresh(lesson)
    return _build_detail(db, kp, lesson)
