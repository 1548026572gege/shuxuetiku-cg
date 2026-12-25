from collections import defaultdict

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.constants import QUESTION_TYPES
from app.db.base import get_db
from app.models.question import Question, QuestionFigure
from app.schemas.paper import RealPaperDetail, RealPaperQuestion, RealPaperSection
from app.schemas.question import PapersGroup
from app.services.paper import SECTION_ORDER

router = APIRouter()


@router.get("", response_model=list[PapersGroup], summary="真题卷库")
def list_papers(year: int | None = None, db: Session = Depends(get_db)) -> list[PapersGroup]:
    stmt = (
        select(
            Question.year,
            Question.paper,
            func.count(Question.id).label("question_count"),
            func.coalesce(func.sum(Question.score), 0).label("total_score"),
            func.sum(case((Question.origin == "真题", 1), else_=0)).label("real_count"),
        )
        .where(Question.status == 2, Question.year.is_not(None))
        .group_by(Question.year, Question.paper)
        .order_by(Question.year.desc())
    )
    if year is not None:
        stmt = stmt.where(Question.year == year)

    rows = db.execute(stmt).all()
    return [
        PapersGroup(
            year=row.year,
            paper=row.paper,
            question_count=row.question_count,
            total_score=float(row.total_score or 0),
            real_count=int(row.real_count or 0),
        )
        for row in rows
    ]


@router.get("/real", response_model=RealPaperDetail, summary="真题卷整卷预览")
def get_real_paper(
    year: int = Query(..., ge=1977, le=2100),
    paper: str | None = Query(None, description="卷别，缺省表示未标注卷别"),
    db: Session = Depends(get_db),
) -> RealPaperDetail:
    conditions = [Question.status == 2, Question.year == year]
    conditions.append(Question.paper == paper if paper else Question.paper.is_(None))
    questions = (
        db.execute(select(Question).where(*conditions).order_by(Question.id)).scalars().all()
    )
    if not questions:
        raise HTTPException(status_code=404, detail="未找到该试卷的题目")

    ids = [question.id for question in questions]
    figures: dict[int, list[str]] = defaultdict(list)
    rows = db.execute(
        select(QuestionFigure.question_id, QuestionFigure.url)
        .where(QuestionFigure.question_id.in_(ids))
        .order_by(QuestionFigure.sort_order, QuestionFigure.id)
    ).all()
    for question_id, url in rows:
        figures[question_id].append(url)

    grouped: dict[int, list[RealPaperQuestion]] = defaultdict(list)
    for question in questions:
        item = RealPaperQuestion.model_validate(question)
        item.figure_urls = figures.get(question.id, [])
        grouped[question.question_type].append(item)

    sections: list[RealPaperSection] = []
    for question_type in sorted(grouped, key=lambda value: SECTION_ORDER.get(value, 9)):
        items = grouped[question_type]
        sections.append(
            RealPaperSection(
                question_type=question_type,
                type_label=QUESTION_TYPES.get(question_type, "综合题"),
                score=round(sum(float(item.score or 0) for item in items), 1),
                has_score=any(item.score is not None for item in items),
                items=items,
            )
        )

    scores = [float(question.score) for question in questions if question.score is not None]
    title = f"{year}年{paper}" if paper else f"{year}年真题卷"
    return RealPaperDetail(
        year=year,
        paper=paper,
        title=title,
        question_count=len(questions),
        total_score=round(sum(scores), 1),
        sections=sections,
    )
