from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_user_id
from app.db.base import get_db
from app.schemas.recommend import AdaptiveIn, AdaptiveOut, RecommendBasis, RecommendItem, RecommendOut
from app.services.recommend import adaptive_next, adjust_difficulty, recommend_questions

router = APIRouter()


@router.get("/daily", response_model=RecommendOut, summary="今日推荐")
def daily_recommend(
    limit: int = Query(10, ge=1, le=20),
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> RecommendOut:
    items, basis = recommend_questions(db, user_id, limit=limit)
    return RecommendOut(
        items=[
            RecommendItem(question=item["question"], reason=item["reason"], kp_name=item["kp_name"])
            for item in items
        ],
        basis=RecommendBasis(**basis),
    )


@router.post("/adaptive", response_model=AdaptiveOut, summary="自适应下一题")
def adaptive_next_question(
    payload: AdaptiveIn,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> AdaptiveOut:
    data = adaptive_next(
        db,
        user_id,
        kp_id=payload.kp_id,
        difficulty=payload.difficulty,
        exclude_ids=payload.exclude_ids,
        last_correct=payload.last_correct,
    )
    if data is None:
        return AdaptiveOut(
            question=None,
            difficulty=adjust_difficulty(payload.difficulty, payload.last_correct),
            reason="",
            message="该考点暂无更多未做题目，换个考点或先去题库练习吧",
        )
    return AdaptiveOut(
        question=data["question"], difficulty=data["difficulty"], reason=data["reason"]
    )
