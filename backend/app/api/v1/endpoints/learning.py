from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_user_id
from app.core.constants import QUESTION_TYPES, label
from app.db.base import get_db
from app.models.knowledge import KnowledgePoint
from app.models.learning import Favorite, StudyPlan, UserAnswer, WrongQuestion
from app.models.question import Question
from app.schemas.common import Message, Page
from app.schemas.learning import (
    AnswerCreate,
    AnswerHistoryItem,
    AnswerOut,
    FavoriteCreate,
    FavoriteOut,
    FavoriteUpdate,
    StudyPlanCreate,
    StudyPlanOut,
    WrongQuestionCreate,
    WrongQuestionOut,
    WrongQuestionUpdate,
)
from app.services.answers import submit_answer
from app.services.judge import judge_answer
from app.services.knowledge import get_descendant_ids
from app.services.review import schedule_new

wrong_router = APIRouter()
favorite_router = APIRouter()
answer_router = APIRouter()
plan_router = APIRouter()

_QUESTION_LOADS = (
    selectinload(WrongQuestion.question).selectinload(Question.primary_kp),
    selectinload(WrongQuestion.question).selectinload(Question.tags),
)

# 解答题作答图片：最多 3 张，且必须是上传接口返回的站内 URL
MAX_ANSWER_IMAGES = 3
UPLOAD_URL_PREFIX = "/static/uploads/"


def _wrong_out(record: WrongQuestion) -> WrongQuestionOut:
    out = WrongQuestionOut.model_validate(record)
    out.due = (
        record.mastery < 2
        and record.next_review_at is not None
        and record.next_review_at <= datetime.now()
    )
    return out


# ---------------- 错题本 ----------------


@wrong_router.get("", response_model=Page[WrongQuestionOut], summary="错题列表")
def list_wrong_questions(
    mastery: int | None = None,
    reason: str | None = None,
    kp_id: int | None = None,
    due_only: bool = False,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> Page[WrongQuestionOut]:
    stmt = select(WrongQuestion).where(WrongQuestion.user_id == user_id)
    if mastery is not None:
        stmt = stmt.where(WrongQuestion.mastery == mastery)
    if due_only:
        stmt = stmt.where(
            WrongQuestion.mastery < 2,
            WrongQuestion.next_review_at.is_not(None),
            WrongQuestion.next_review_at <= datetime.now(),
        )
    if reason:
        stmt = stmt.where(WrongQuestion.reason == reason)
    if kp_id is not None:
        ids = get_descendant_ids(db, kp_id)
        stmt = stmt.where(
            WrongQuestion.question.has(
                Question.primary_kp_id.in_(ids) | Question.knowledge_points.any(KnowledgePoint.id.in_(ids))
            )
        )
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    items = (
        db.execute(
            stmt.options(*_QUESTION_LOADS)
            .order_by(WrongQuestion.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return Page[WrongQuestionOut](
        items=[_wrong_out(item) for item in items], total=total, page=page, page_size=page_size
    )


@wrong_router.post("", response_model=WrongQuestionOut, summary="加入错题本")
def create_wrong_question(
    payload: WrongQuestionCreate,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> WrongQuestionOut:
    question = db.get(Question, payload.question_id)
    if question is None:
        raise HTTPException(status_code=404, detail="题目不存在")
    existing = db.execute(
        select(WrongQuestion).where(
            WrongQuestion.user_id == user_id, WrongQuestion.question_id == payload.question_id
        )
    ).scalars().first()
    if existing is None:
        existing = WrongQuestion(user_id=user_id, question_id=payload.question_id, reason=payload.reason)
        schedule_new(existing)
        db.add(existing)
    elif payload.reason:
        existing.reason = payload.reason
    db.commit()
    db.refresh(existing)
    return _wrong_out(existing)


@wrong_router.get("/due", response_model=list[WrongQuestionOut], summary="到期复习的错题")
def list_due_wrong_questions(
    db: Session = Depends(get_db), user_id: int = Depends(require_user_id)
) -> list[WrongQuestionOut]:
    records = db.execute(
        select(WrongQuestion)
        .where(
            WrongQuestion.user_id == user_id,
            WrongQuestion.mastery < 2,
            WrongQuestion.next_review_at.is_not(None),
            WrongQuestion.next_review_at <= datetime.now(),
        )
        .options(*_QUESTION_LOADS)
        .order_by(WrongQuestion.next_review_at)
    ).scalars().all()
    return [_wrong_out(record) for record in records]


@wrong_router.patch("/{wrong_id}", response_model=WrongQuestionOut, summary="更新错题")
def update_wrong_question(
    wrong_id: int,
    payload: WrongQuestionUpdate,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> WrongQuestionOut:
    record = db.get(WrongQuestion, wrong_id)
    if record is None or record.user_id != user_id:
        raise HTTPException(status_code=404, detail="错题记录不存在")
    if payload.reason is not None:
        record.reason = payload.reason
    if payload.mastery is not None:
        record.mastery = payload.mastery
        if payload.mastery == 2:
            record.review_stage = 4
            record.next_review_at = None
        elif record.next_review_at is None:
            schedule_new(record)
    if payload.retry:
        record.retry_count += 1
        record.last_answered_at = datetime.now()
    db.commit()
    db.refresh(record)
    return _wrong_out(record)


@wrong_router.delete("/{wrong_id}", response_model=Message, summary="移出错题本")
def delete_wrong_question(
    wrong_id: int, db: Session = Depends(get_db), user_id: int = Depends(require_user_id)
) -> Message:
    record = db.get(WrongQuestion, wrong_id)
    if record is None or record.user_id != user_id:
        raise HTTPException(status_code=404, detail="错题记录不存在")
    db.delete(record)
    db.commit()
    return Message(detail="已移出错题本")


# ---------------- 收藏 ----------------


@favorite_router.get("", response_model=Page[FavoriteOut], summary="收藏列表")
def list_favorites(
    keyword: str | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> Page[FavoriteOut]:
    stmt = select(Favorite).where(Favorite.user_id == user_id)
    if keyword:
        like = f"%{keyword}%"
        stmt = stmt.where(Favorite.question.has(Question.stem.like(like)))
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    items = (
        db.execute(
            stmt.options(
                selectinload(Favorite.question).selectinload(Question.primary_kp),
                selectinload(Favorite.question).selectinload(Question.tags),
            )
            .order_by(Favorite.id.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        .scalars()
        .all()
    )
    return Page[FavoriteOut](items=list(items), total=total, page=page, page_size=page_size)


@favorite_router.post("", response_model=FavoriteOut, summary="收藏题目")
def create_favorite(
    payload: FavoriteCreate,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> FavoriteOut:
    if db.get(Question, payload.question_id) is None:
        raise HTTPException(status_code=404, detail="题目不存在")
    existing = db.execute(
        select(Favorite).where(Favorite.user_id == user_id, Favorite.question_id == payload.question_id)
    ).scalars().first()
    if existing is None:
        existing = Favorite(user_id=user_id, question_id=payload.question_id, note=payload.note)
        db.add(existing)
    elif payload.note is not None:
        existing.note = payload.note
    db.commit()
    db.refresh(existing)
    return FavoriteOut.model_validate(existing)


@favorite_router.patch("/{favorite_id}", response_model=FavoriteOut, summary="更新收藏笔记")
def update_favorite(
    favorite_id: int,
    payload: FavoriteUpdate,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> FavoriteOut:
    record = db.get(Favorite, favorite_id)
    if record is None or record.user_id != user_id:
        raise HTTPException(status_code=404, detail="收藏记录不存在")
    record.note = payload.note
    db.commit()
    db.refresh(record)
    return FavoriteOut.model_validate(record)


@favorite_router.delete("/{favorite_id}", response_model=Message, summary="取消收藏")
def delete_favorite(
    favorite_id: int, db: Session = Depends(get_db), user_id: int = Depends(require_user_id)
) -> Message:
    record = db.get(Favorite, favorite_id)
    if record is None or record.user_id != user_id:
        raise HTTPException(status_code=404, detail="收藏记录不存在")
    db.delete(record)
    db.commit()
    return Message(detail="已取消收藏")


# ---------------- 作答记录 ----------------


@answer_router.post("", response_model=AnswerOut, summary="提交作答（客观题自动判分）")
def create_answer(
    payload: AnswerCreate,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> AnswerOut:
    question = db.get(Question, payload.question_id)
    if question is None:
        raise HTTPException(status_code=404, detail="题目不存在")

    image_urls = payload.image_urls or []
    text = (payload.answer or "").strip()
    # 选择/填空属于客观题：空答案无法判分，直接拦截，避免产生无效作答记录
    if question.question_type in (1, 2, 3) and not text:
        raise HTTPException(status_code=400, detail="请先选择或填写答案再提交")
    # 解答题进批改队列至少要有一份作答内容（文字或图片），空白记录没有批改价值
    if question.question_type in (4, 5, 6) and not text and not image_urls:
        raise HTTPException(status_code=400, detail="请先填写作答内容或上传作答图片再提交")

    if len(image_urls) > MAX_ANSWER_IMAGES:
        raise HTTPException(status_code=400, detail="作答图片最多 3 张")
    for url in image_urls:
        if not url.startswith(UPLOAD_URL_PREFIX):
            raise HTTPException(status_code=400, detail="作答图片地址无效，请重新上传")

    record, final, auto_collected, wrong = submit_answer(
        db,
        user_id,
        question,
        payload.answer,
        self_assessment=payload.is_correct,
        mode=payload.mode,
        duration=payload.duration,
        image_urls=image_urls,
    )
    db.commit()
    db.refresh(record)
    result = AnswerOut.model_validate(record)
    result.is_correct = final
    result.auto_judged = judge_answer(question.question_type, question.answer, payload.answer) is not None
    result.auto_collected = auto_collected
    if wrong is not None:
        result.review_stage = wrong.review_stage
        result.next_review_at = wrong.next_review_at
    return result


@answer_router.get("", response_model=Page[AnswerOut], summary="作答历史")
def list_answers(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> Page[AnswerOut]:
    stmt = select(UserAnswer).where(UserAnswer.user_id == user_id)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    items = (
        db.execute(stmt.order_by(UserAnswer.id.desc()).offset((page - 1) * page_size).limit(page_size))
        .scalars()
        .all()
    )
    return Page[AnswerOut](items=list(items), total=total, page=page, page_size=page_size)


@answer_router.get(
    "/history",
    response_model=Page[AnswerHistoryItem],
    summary="作答历史（含题目摘要、得分与评语）",
)
def list_answer_history(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> Page[AnswerHistoryItem]:
    total = db.execute(
        select(func.count(UserAnswer.id)).where(UserAnswer.user_id == user_id)
    ).scalar_one()
    rows = db.execute(
        select(UserAnswer, Question)
        .join(Question, UserAnswer.question_id == Question.id)
        .where(UserAnswer.user_id == user_id)
        .order_by(UserAnswer.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = []
    for answer, question in rows:
        is_objective = question.question_type in (1, 2, 3)
        max_score = (
            5.0
            if is_objective
            else float(question.score) if question.score is not None else 10.0
        )
        stem = (question.stem or "").strip().replace("\n", " ")
        if len(stem) > 120:
            stem = f"{stem[:120]}…"
        items.append(
            AnswerHistoryItem(
                id=answer.id,
                question_id=question.id,
                question_code=question.code,
                question_type=question.question_type,
                type_label=label(QUESTION_TYPES, question.question_type),
                stem=stem,
                answer=answer.answer,
                standard_answer=question.answer,
                is_correct=answer.is_correct,
                score=float(answer.score) if answer.score is not None else None,
                max_score=max_score,
                comment=answer.comment,
                mode=answer.mode,
                duration=answer.duration,
                created_at=answer.created_at,
            )
        )
    return Page[AnswerHistoryItem](items=items, total=total, page=page, page_size=page_size)


# ---------------- 学习计划 ----------------


@plan_router.get("", response_model=list[StudyPlanOut], summary="学习计划列表")
def list_plans(db: Session = Depends(get_db), user_id: int = Depends(require_user_id)) -> list[StudyPlanOut]:
    plans = db.execute(
        select(StudyPlan).where(StudyPlan.user_id == user_id).order_by(StudyPlan.id.desc())
    ).scalars().all()
    return [StudyPlanOut.model_validate(plan) for plan in plans]


@plan_router.post("", response_model=StudyPlanOut, summary="创建学习计划")
def create_plan(
    payload: StudyPlanCreate,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> StudyPlanOut:
    plan = StudyPlan(user_id=user_id, **payload.model_dump())
    if plan.start_date is None:
        plan.start_date = date.today()
    db.add(plan)
    db.commit()
    db.refresh(plan)
    return StudyPlanOut.model_validate(plan)


@plan_router.patch("/{plan_id}", response_model=StudyPlanOut, summary="更新计划进度")
def update_plan(
    plan_id: int,
    progress: int = Query(..., ge=0, le=100),
    status: str | None = None,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> StudyPlanOut:
    plan = db.get(StudyPlan, plan_id)
    if plan is None or plan.user_id != user_id:
        raise HTTPException(status_code=404, detail="学习计划不存在")
    plan.progress = progress
    if status:
        plan.status = status
    db.commit()
    db.refresh(plan)
    return StudyPlanOut.model_validate(plan)


@plan_router.delete("/{plan_id}", response_model=Message, summary="删除学习计划")
def delete_plan(plan_id: int, db: Session = Depends(get_db), user_id: int = Depends(require_user_id)) -> Message:
    plan = db.get(StudyPlan, plan_id)
    if plan is None or plan.user_id != user_id:
        raise HTTPException(status_code=404, detail="学习计划不存在")
    db.delete(plan)
    db.commit()
    return Message(detail="已删除")
