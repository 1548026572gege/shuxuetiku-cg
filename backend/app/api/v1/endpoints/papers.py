from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.models.question import Question
from app.schemas.question import PapersGroup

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
