"""教师人工批改：待批改队列与给分评语。

演示环境暂不区分教师角色：只要登录即可进入队列并批改（页面上有小字说明）。
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_user_id
from app.core.constants import QUESTION_TYPES, label
from app.db.base import get_db
from app.models.content import ContentAudit
from app.models.learning import User, UserAnswer
from app.models.question import Question
from app.schemas.common import Page
from app.schemas.grading import GradeIn, GradeResult, PendingGradeItem
from app.services.answers import collect_wrong_question

router = APIRouter()

# 需要人工批改的主观题型：解答题 / 证明题 / 应用题
SOLVE_TYPES = (4, 5, 6)
# 题目未标注分值时按 10 分计
DEFAULT_MAX_SCORE = 10.0
# 得分率低于该阈值视为未掌握，自动收录错题（与自动判分口径一致）
PASS_RATIO = 0.6


def _max_score(question: Question) -> float:
    return float(question.score) if question.score is not None else DEFAULT_MAX_SCORE


def _user_name(user: User) -> str:
    return user.nickname or user.username


def _ai_suggestions(db: Session, question_ids: list[int]) -> dict[int, str]:
    """取每道题最新一条 AI 批改建议（content_audit 中 source="ai"）。"""
    if not question_ids:
        return {}
    records = db.execute(
        select(ContentAudit)
        .where(ContentAudit.question_id.in_(question_ids), ContentAudit.source == "ai")
        .order_by(ContentAudit.id.desc())
    ).scalars().all()
    result: dict[int, str] = {}
    for record in records:
        # 倒序遍历，首次出现即为最新一条
        result.setdefault(record.question_id, record.output)
    return result


@router.get("/grading/pending", response_model=Page[PendingGradeItem], summary="待人工批改的解答题作答")
def list_pending_grades(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> Page[PendingGradeItem]:
    stmt = (
        select(UserAnswer, User)
        .join(Question, UserAnswer.question_id == Question.id)
        .join(User, UserAnswer.user_id == User.id)
        .where(Question.question_type.in_(SOLVE_TYPES), UserAnswer.reviewed_at.is_(None))
    )
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(
        stmt.options(selectinload(UserAnswer.question))
        .order_by(UserAnswer.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    ai_map = _ai_suggestions(db, [record.question_id for record, _ in rows])

    items = [
        PendingGradeItem(
            answer_id=record.id,
            question_id=question.id,
            question_code=question.code,
            stem=question.stem,
            question_type=question.question_type,
            type_label=label(QUESTION_TYPES, question.question_type),
            max_score=_max_score(question),
            user_answer=record.answer,
            student_name=_user_name(student),
            created_at=record.created_at,
            ai_suggestion=ai_map.get(question.id),
        )
        for record, student in rows
        for question in [record.question]
    ]
    return Page[PendingGradeItem](items=items, total=total, page=page, page_size=page_size)


@router.post("/grading/{answer_id}", response_model=GradeResult, summary="教师人工批改")
def grade_answer(
    answer_id: int,
    payload: GradeIn,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> GradeResult:
    record = db.get(UserAnswer, answer_id)
    if record is None:
        raise HTTPException(status_code=404, detail="作答记录不存在")
    question = db.get(Question, record.question_id)
    if question is None:
        raise HTTPException(status_code=404, detail="题目不存在")
    if question.question_type not in SOLVE_TYPES:
        raise HTTPException(status_code=400, detail="客观题由系统自动判分，无需人工批改")
    if record.reviewed_at is not None:
        raise HTTPException(status_code=409, detail="该作答已批改")

    max_score = _max_score(question)
    if payload.score < 0 or payload.score > max_score:
        raise HTTPException(status_code=400, detail=f"分数需在 0—{max_score:g} 之间")

    record.score = payload.score
    record.comment = (payload.comment or "").strip() or None
    record.grader_id = user_id
    record.reviewed_at = datetime.now()

    # 得分率不足 60%：与自动判分一致，自动收录进该学生的错题本
    if payload.score < max_score * PASS_RATIO:
        collect_wrong_question(db, record.user_id, question.id)

    db.commit()
    db.refresh(record)

    grader = db.get(User, user_id)
    return GradeResult(
        answer_id=record.id,
        score=float(record.score),
        comment=record.comment,
        grader_name=_user_name(grader) if grader is not None else "未知用户",
        reviewed_at=record.reviewed_at,
    )
