from datetime import date

from fastapi import APIRouter, Depends
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.db.base import get_db
from app.models.knowledge import KnowledgePoint
from app.models.question import Question
from app.schemas.question import HomeOverview, QuestionBrief
from app.services.knowledge import build_knowledge_tree

router = APIRouter()


def _countdown_days() -> int:
    today = date.today()
    exam = date(today.year, 6, 7)
    if today > exam:
        exam = date(today.year + 1, 6, 7)
    return (exam - today).days


@router.get("", response_model=HomeOverview, summary="首页概览")
def home_overview(db: Session = Depends(get_db)) -> HomeOverview:
    def count_where(*conditions) -> int:
        return db.execute(select(func.count(Question.id)).where(Question.status == 2, *conditions)).scalar_one()

    question_total = count_where()
    real_total = count_where(Question.origin == "真题")
    master_total = count_where(Question.origin == "母题")
    variant_total = count_where(Question.origin == "变式")

    years = [y for y in db.execute(select(Question.year).where(Question.year.is_not(None))).scalars() if y]
    paper_total = db.execute(
        select(func.count()).select_from(
            select(Question.year, Question.paper)
            .where(Question.year.is_not(None), Question.paper.is_not(None))
            .distinct()
            .subquery()
        )
    ).scalar_one()

    daily_question = None
    if question_total:
        offset = date.today().toordinal() % question_total
        daily_question = (
            db.execute(
                select(Question)
                .where(Question.status == 2)
                .order_by(Question.id)
                .offset(offset)
                .limit(1)
                .options(selectinload(Question.primary_kp), selectinload(Question.tags))
            )
            .scalars()
            .first()
        )

    tree = build_knowledge_tree(db)
    high_freq_points: list[dict] = []

    def walk(nodes: list[dict]) -> None:
        for node in nodes:
            if node["level"] == 3 and node["exam_frequency"] == "高频":
                high_freq_points.append(
                    {"id": node["id"], "name": node["name"], "question_count": node["question_count"]}
                )
            walk(node["children"])

    walk(tree)

    return HomeOverview(
        question_total=question_total,
        real_total=real_total,
        master_total=master_total,
        variant_total=variant_total,
        kp_total=db.execute(select(func.count()).select_from(KnowledgePoint)).scalar_one(),
        paper_total=paper_total,
        year_span=[min(years), max(years)] if years else [],
        countdown_days=_countdown_days(),
        daily_question=QuestionBrief.model_validate(daily_question) if daily_question else None,
        high_freq_points=high_freq_points[:8],
        modules=[
            {"id": node["id"], "name": node["name"], "question_count": node["question_count"], "child_count": len(node["children"])}
            for node in tree
        ],
    )
