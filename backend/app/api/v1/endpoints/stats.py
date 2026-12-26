from fastapi import APIRouter, Depends
from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.api.deps import require_user_id
from app.db.base import get_db
from app.models.knowledge import KnowledgePoint
from app.models.learning import Favorite, UserAnswer, WrongQuestion
from app.models.question import Question
from app.schemas.learning import AnswerOut, MasteryItem, StatsOverview
from app.services.knowledge import find_node_path

router = APIRouter()


@router.get("/overview", response_model=StatsOverview, summary="学习概况")
def stats_overview(
    db: Session = Depends(get_db), user_id: int = Depends(require_user_id)
) -> StatsOverview:
    answered_total = db.execute(
        select(func.count(UserAnswer.id)).where(UserAnswer.user_id == user_id)
    ).scalar_one()
    correct_total = db.execute(
        select(func.count(UserAnswer.id)).where(UserAnswer.user_id == user_id, UserAnswer.is_correct.is_(True))
    ).scalar_one()
    wrong_total = db.execute(
        select(func.count(WrongQuestion.id)).where(WrongQuestion.user_id == user_id)
    ).scalar_one()
    wrong_unmastered = db.execute(
        select(func.count(WrongQuestion.id)).where(
            WrongQuestion.user_id == user_id, WrongQuestion.mastery == 0
        )
    ).scalar_one()
    favorite_total = db.execute(
        select(func.count(Favorite.id)).where(Favorite.user_id == user_id)
    ).scalar_one()

    rows = db.execute(
        select(
            KnowledgePoint.id,
            KnowledgePoint.name,
            func.count(WrongQuestion.id).label("total"),
            func.sum(case((WrongQuestion.mastery == 2, 1), else_=0)).label("mastered"),
        )
        .join(Question, Question.primary_kp_id == KnowledgePoint.id)
        .join(WrongQuestion, WrongQuestion.question_id == Question.id)
        .where(WrongQuestion.user_id == user_id)
        .group_by(KnowledgePoint.id, KnowledgePoint.name)
        .order_by(func.count(WrongQuestion.id).desc())
    ).all()

    mastery = []
    for row in rows:
        path = find_node_path(db, row.id)
        mastery.append(
            MasteryItem(
                kp_id=row.id,
                kp_name=row.name,
                module_name=path[0].name if path else None,
                total=row.total,
                mastered=int(row.mastered or 0),
                rate=round(float(row.mastered or 0) / row.total * 100, 1) if row.total else 0.0,
            )
        )

    recent = db.execute(
        select(UserAnswer)
        .where(UserAnswer.user_id == user_id)
        .order_by(UserAnswer.id.desc())
        .limit(10)
    ).scalars().all()

    return StatsOverview(
        answered_total=answered_total,
        correct_total=correct_total,
        correct_rate=round(correct_total / answered_total * 100, 1) if answered_total else 0.0,
        wrong_total=wrong_total,
        wrong_unmastered=wrong_unmastered,
        favorite_total=favorite_total,
        mastery=mastery,
        recent_answers=[AnswerOut.model_validate(item) for item in recent],
    )
