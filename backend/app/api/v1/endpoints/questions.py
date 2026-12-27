from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import Select, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import optional_user_id
from app.api.v1.endpoints.schools import visible_school_ids
from app.db.base import get_db
from app.models.knowledge import KnowledgePoint
from app.models.learning import Favorite, WrongQuestion
from app.models.question import Question, QuestionFigure, QuestionRelation, Tag
from app.schemas.common import Page
from app.schemas.question import (
    KnowledgePointBrief,
    QuestionBrief,
    QuestionDetail,
    QuestionFilters,
    RelatedQuestion,
)
from app.services.knowledge import get_descendant_ids
from app.services.text_search import search_question_ids

router = APIRouter()

_REVERSE_RELATION = {"变式": "母题", "母题": "变式", "真题": "真题", "同类": "同类"}


def _apply_filters(
    stmt: Select[Any],
    db: Session,
    *,
    keyword: str | None = None,
    year: int | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    paper: str | None = None,
    region: str | None = None,
    origin: str | None = None,
    stage: str | None = None,
    question_type: int | None = None,
    difficulty: int | None = None,
    difficulty_min: int | None = None,
    difficulty_max: int | None = None,
    kp_id: int | None = None,
    tag: str | None = None,
    school_ids: list[int] | None = None,
    scope: str = "all",
) -> Select[Any]:
    conditions = [Question.status == 2]
    # 校本题库隔离：公共题（school_id 为空）+ 我加入/创建的学校下的题；未登录只看公共题
    if school_ids:
        conditions.append(or_(Question.school_id.is_(None), Question.school_id.in_(school_ids)))
    else:
        conditions.append(Question.school_id.is_(None))
    # 范围筛选：全部可见 / 仅公共 / 仅校本
    if scope == "public":
        conditions.append(Question.school_id.is_(None))
    elif scope == "school":
        conditions.append(Question.school_id.is_not(None))
    if keyword:
        # 优先走全文索引（默认 SQLite FTS5，可切 OpenSearch）；索引缺失或零命中时回退 LIKE
        fts_ids = search_question_ids(db, keyword)
        if fts_ids:
            conditions.append(Question.id.in_(fts_ids))
        else:
            like = f"%{keyword.strip()}%"
            conditions.append(
                or_(
                    Question.stem.like(like),
                    Question.answer.like(like),
                    Question.analysis.like(like),
                    Question.code.like(like),
                )
            )
    if year is not None:
        conditions.append(Question.year == year)
    if year_from is not None:
        conditions.append(Question.year >= year_from)
    if year_to is not None:
        conditions.append(Question.year <= year_to)
    if paper:
        conditions.append(Question.paper == paper)
    if region:
        conditions.append(Question.region == region)
    if origin:
        conditions.append(Question.origin == origin)
    if stage:
        conditions.append(Question.stage == stage)
    if question_type is not None:
        conditions.append(Question.question_type == question_type)
    if difficulty is not None:
        conditions.append(Question.difficulty == difficulty)
    if difficulty_min is not None:
        conditions.append(Question.difficulty >= difficulty_min)
    if difficulty_max is not None:
        conditions.append(Question.difficulty <= difficulty_max)
    if kp_id is not None:
        # 题型（第四级）目前不单独挂题，按所属考点取题
        node = db.get(KnowledgePoint, kp_id)
        scope_id = node.parent_id if node is not None and node.level == 4 else kp_id
        ids = get_descendant_ids(db, scope_id or kp_id)
        conditions.append(
            or_(
                Question.primary_kp_id.in_(ids),
                Question.knowledge_points.any(KnowledgePoint.id.in_(ids)),
            )
        )
    if tag:
        conditions.append(Question.tags.any(Tag.name == tag))
    return stmt.where(*conditions)


def _apply_sort(stmt: Select[Any], sort: str) -> Select[Any]:
    if sort == "difficulty_asc":
        return stmt.order_by(Question.difficulty.asc(), Question.id.asc())
    if sort == "difficulty_desc":
        return stmt.order_by(Question.difficulty.desc(), Question.id.asc())
    if sort == "year_asc":
        return stmt.order_by(Question.year.asc().nulls_last(), Question.id.asc())
    return stmt.order_by(Question.year.desc().nulls_last(), Question.id.desc())


@router.get("", response_model=Page[QuestionBrief], summary="题库检索")
def list_questions(
    keyword: str | None = Query(None, description="题干/答案/解析/编码关键词"),
    year: int | None = None,
    year_from: int | None = None,
    year_to: int | None = None,
    paper: str | None = None,
    region: str | None = None,
    origin: str | None = None,
    stage: str | None = None,
    question_type: int | None = None,
    difficulty: int | None = None,
    difficulty_min: int | None = None,
    difficulty_max: int | None = None,
    kp_id: int | None = None,
    tag: str | None = None,
    scope: str = Query(
        "all", pattern="^(all|public|school)$", description="范围：全部可见/仅公共/仅校本"
    ),
    sort: str = Query("latest", pattern="^(latest|year_asc|difficulty_asc|difficulty_desc)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    user_id: int | None = Depends(optional_user_id),
) -> Page[QuestionBrief]:
    stmt = _apply_filters(
        select(Question),
        db,
        keyword=keyword,
        year=year,
        year_from=year_from,
        year_to=year_to,
        paper=paper,
        region=region,
        origin=origin,
        stage=stage,
        question_type=question_type,
        difficulty=difficulty,
        difficulty_min=difficulty_min,
        difficulty_max=difficulty_max,
        kp_id=kp_id,
        tag=tag,
        school_ids=visible_school_ids(db, user_id),
        scope=scope,
    )
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    items = (
        db.execute(
            _apply_sort(stmt, sort)
            .options(selectinload(Question.primary_kp), selectinload(Question.tags))
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return Page[QuestionBrief](items=list(items), total=total, page=page, page_size=page_size)


@router.get("/filters", response_model=QuestionFilters, summary="可用筛选条件")
def question_filters(db: Session = Depends(get_db)) -> QuestionFilters:
    years = [y for y in db.execute(select(Question.year).distinct().order_by(Question.year.desc())).scalars() if y]
    papers = [p for p in db.execute(select(Question.paper).distinct()).scalars() if p]
    regions = [r for r in db.execute(select(Question.region).distinct()).scalars() if r]
    stages = [s for s in db.execute(select(Question.stage).distinct()).scalars() if s]
    origins = [o for o in db.execute(select(Question.origin).distinct()).scalars() if o]
    kps = db.execute(
        select(KnowledgePoint).where(KnowledgePoint.level.in_([3, 4])).order_by(KnowledgePoint.id)
    ).scalars()
    return QuestionFilters(
        years=sorted(years, reverse=True),
        papers=sorted(papers),
        regions=sorted(regions),
        stages=stages,
        origins=origins,
        knowledge_points=[KnowledgePointBrief.model_validate(kp) for kp in kps],
    )


@router.get("/{question_id}", response_model=QuestionDetail, summary="题目详情")
def get_question(
    question_id: int,
    db: Session = Depends(get_db),
    user_id: int | None = Depends(optional_user_id),
) -> QuestionDetail:
    stmt = (
        select(Question)
        .where(Question.id == question_id)
        .options(
            selectinload(Question.primary_kp),
            selectinload(Question.knowledge_points),
            selectinload(Question.tags),
            selectinload(Question.relations_from).selectinload(QuestionRelation.to_question),
            selectinload(Question.relations_to).selectinload(QuestionRelation.from_question),
        )
    )
    question = db.execute(stmt).scalars().first()
    if question is None:
        raise HTTPException(status_code=404, detail="题目不存在")
    # 校本题库隔离：不属于我加入/创建的学校的题目按不存在处理
    if question.school_id is not None and question.school_id not in visible_school_ids(db, user_id):
        raise HTTPException(status_code=404, detail="题目不存在")

    relations: list[RelatedQuestion] = []
    for rel in question.relations_from:
        target = rel.to_question
        relations.append(
            RelatedQuestion(
                id=target.id,
                code=target.code,
                origin=target.origin,
                stem=target.stem,
                difficulty=target.difficulty,
                relation_type=rel.relation_type,
                change_point=rel.change_point,
                note=rel.note,
            )
        )
    for rel in question.relations_to:
        target = rel.from_question
        relations.append(
            RelatedQuestion(
                id=target.id,
                code=target.code,
                origin=target.origin,
                stem=target.stem,
                difficulty=target.difficulty,
                relation_type=_REVERSE_RELATION.get(rel.relation_type, rel.relation_type),
                change_point=rel.change_point,
                note=rel.note,
            )
        )

    detail = QuestionDetail.model_validate(question)
    detail.relations = relations
    figures = db.execute(
        select(QuestionFigure)
        .where(QuestionFigure.question_id == question_id)
        .order_by(QuestionFigure.sort_order, QuestionFigure.id)
    ).scalars().all()
    detail.figure_urls = [f.url for f in figures]
    detail.is_favorite = user_id is not None and (
        db.execute(
            select(Favorite.id).where(Favorite.user_id == user_id, Favorite.question_id == question_id)
        ).first()
        is not None
    )
    detail.in_wrong_book = user_id is not None and (
        db.execute(
            select(WrongQuestion.id).where(
                WrongQuestion.user_id == user_id, WrongQuestion.question_id == question_id
            )
        ).first()
        is not None
    )
    return detail
