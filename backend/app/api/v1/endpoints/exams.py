"""整卷限时模拟：交卷判分与成绩记录。"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import TEACHER_ROLES, require_user, require_user_id
from app.core.constants import QUESTION_TYPES, label
from app.db.base import get_db
from app.models.learning import PaperRecord, User, UserAnswer
from app.models.question import Question
from app.schemas.exam import (
    ExamDetailItem,
    ExamDetailOut,
    ExamRecordOut,
    ExamResult,
    ExamResultItem,
    ExamSubmit,
)
from app.services import tracing
from app.services.answers import submit_answer

router = APIRouter()

# 真题卷多数未标注分值：客观题按高考惯例每题 5 分，主观题不自动计分
OBJECTIVE_SCORE = 5.0
# 解答题未标注分值时按 10 分计，与阅卷台口径一致
SUBJECTIVE_DEFAULT_SCORE = 10.0
OBJECTIVE_TYPES = (1, 2, 3)


@router.post("/submit", response_model=ExamResult, summary="整卷交卷（客观题自动判分）")
def submit_exam(
    payload: ExamSubmit,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> ExamResult:
    questions = (
        db.execute(
            select(Question).where(Question.year == payload.year, Question.paper == payload.paper)
        )
        .scalars()
        .all()
    )
    if not questions:
        raise HTTPException(status_code=404, detail="试卷不存在")

    answers = {item.question_id: item.answer for item in payload.answers}
    results: list[ExamResultItem] = []
    score = 0.0
    total = 0.0
    correct_count = 0
    objective_count = 0
    wrong_collected = 0
    subjective_count = 0

    # 先落成绩记录拿到 id：每道题的作答都要挂在这次整卷记录下，解答题据此进入批改队列
    record = PaperRecord(
        user_id=user_id,
        year=payload.year,
        paper=payload.paper,
        score=0.0,
        total_score=0.0,
        duration=payload.duration,
    )
    db.add(record)
    db.flush()

    for question in sorted(questions, key=lambda item: item.code):
        user_answer = answers.get(question.id)
        is_objective = question.question_type in (1, 2, 3)
        # 模拟考试中未作答的客观题按答错处理（计 0 分并收录错题）
        self_assessment = (
            False if is_objective and not (user_answer or "").strip() else None
        )
        answer_record, final, collected, _ = submit_answer(
            db,
            user_id,
            question,
            user_answer,
            self_assessment=self_assessment,
            mode="exam",
            duration=None,
            # 整卷的追踪统一放到下面写回 is_correct 之后，避免一次作答被计入两次
            track=False,
        )
        wrong_collected += int(collected)

        # 满分口径与试卷页一致：优先用题目自带分值（客观题 5、解答题 12），缺省时按客观 5 分、解答 10 分
        if question.score is not None:
            full_score = float(question.score)
        else:
            full_score = OBJECTIVE_SCORE if is_objective else SUBJECTIVE_DEFAULT_SCORE
        earned = full_score if final is True else 0.0
        score += earned
        total += full_score
        correct_count += int(final is True)
        objective_count += int(is_objective)
        subjective_count += int(not is_objective)

        # 客观题记对错与得分；解答题留空（is_correct/score 均为 NULL）等教师批改后再计分
        answer_record.paper_record_id = record.id
        answer_record.is_correct = final
        answer_record.score = earned if is_objective else None

        # 知识追踪：只追踪有对错可言的客观题；解答题要等人工批改，
        # 批改链路不回调追踪，避免把「批改」与「作答」两种证据混在一起
        if is_objective and final is not None:
            tracing.apply_answer(db, user_id, question, final)

        results.append(
            ExamResultItem(
                question_id=question.id,
                code=question.code,
                question_type=question.question_type,
                is_correct=final,
                user_answer=user_answer,
                standard_answer=question.answer,
                score=full_score,
                earned=earned,
            )
        )

    record.score = score
    record.total_score = total
    db.commit()
    db.refresh(record)

    return ExamResult(
        record_id=record.id,
        score=score,
        total_score=total,
        correct_count=correct_count,
        objective_count=objective_count,
        subjective_count=subjective_count,
        wrong_collected=wrong_collected,
        duration=payload.duration,
        results=results,
    )


@router.get("/records", response_model=list[ExamRecordOut], summary="我的模拟成绩")
def list_records(
    db: Session = Depends(get_db), user_id: int = Depends(require_user_id)
) -> list[ExamRecordOut]:
    records = db.execute(
        select(PaperRecord).where(PaperRecord.user_id == user_id).order_by(PaperRecord.id.desc())
    ).scalars().all()
    return [ExamRecordOut.model_validate(record) for record in records]


@router.get(
    "/records/{record_id}",
    response_model=ExamDetailOut,
    summary="成绩详情（逐题作答、得分与评语）",
)
def record_detail(
    record_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_user),
) -> ExamDetailOut:
    record = db.get(PaperRecord, record_id)
    # 本人可看自己的成绩，教师/管理员可看任意学生的成绩
    if record is None or (record.user_id != user.id and user.role not in TEACHER_ROLES):
        raise HTTPException(status_code=404, detail="成绩记录不存在")

    rows = db.execute(
        select(UserAnswer, Question, User)
        .join(Question, UserAnswer.question_id == Question.id)
        .outerjoin(User, UserAnswer.grader_id == User.id)
        .where(UserAnswer.paper_record_id == record_id)
        .order_by(Question.code)
    ).all()

    items: list[ExamDetailItem] = []
    objective_count = correct_count = graded_count = pending_count = 0
    for answer, question, grader in rows:
        is_objective = question.question_type in OBJECTIVE_TYPES
        if is_objective:
            objective_count += 1
            correct_count += int(answer.is_correct is True)
        max_score = (
            OBJECTIVE_SCORE
            if is_objective
            else float(question.score) if question.score is not None else SUBJECTIVE_DEFAULT_SCORE
        )
        if answer.reviewed_at is not None:
            status = "graded"
            graded_count += 1
        elif is_objective:
            status = "auto"
        else:
            status = "pending"
            pending_count += 1
        items.append(
            ExamDetailItem(
                answer_id=answer.id,
                question_id=question.id,
                code=question.code,
                question_type=question.question_type,
                type_label=label(QUESTION_TYPES, question.question_type),
                stem=question.stem,
                user_answer=answer.answer,
                standard_answer=question.answer,
                analysis=question.analysis,
                is_correct=answer.is_correct,
                score=float(answer.score) if answer.score is not None else None,
                max_score=max_score,
                status=status,
                comment=answer.comment,
                grader_name=(grader.nickname or grader.username) if grader is not None else None,
                reviewed_at=answer.reviewed_at,
                image_urls=answer.image_urls or [],
            )
        )

    return ExamDetailOut(
        record=ExamRecordOut.model_validate(record),
        objective_count=objective_count,
        correct_count=correct_count,
        graded_count=graded_count,
        pending_count=pending_count,
        items=items,
    )
