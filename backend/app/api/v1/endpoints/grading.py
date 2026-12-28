"""教师人工批改：待批改队列、批改历史、统计与学生可见评分。

仅教师与管理员可以批改：学生提交后进入待批改队列，由教师评分并回写整卷成绩。
"""

from __future__ import annotations

from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session, aliased, selectinload

from app.api.deps import require_teacher, require_user_id
from app.core.constants import QUESTION_TYPES, label
from app.db.base import get_db
from app.models.content import ContentAudit
from app.models.learning import PaperRecord, User, UserAnswer
from app.models.question import Question, QuestionFigure
from app.schemas.common import Page
from app.schemas.exam import ExamRecordOut
from app.schemas.grading import (
    GradeHistoryItem,
    GradeIn,
    GradeResult,
    GradeSummary,
    MyGradeItem,
    PendingGradeItem,
    StudentScoreItem,
)
from app.services.answers import collect_wrong_question

router = APIRouter()

# 需要人工批改的主观题型：解答题 / 证明题 / 应用题
SOLVE_TYPES = (4, 5, 6)
# 整卷里的客观题型：选择 / 多选 / 填空（由系统自动判分）
OBJECTIVE_TYPES = (1, 2, 3)
# 题目未标注分值时按 10 分计
DEFAULT_MAX_SCORE = 10.0
# 得分率低于该阈值视为未掌握，自动收录错题（与自动判分口径一致）
PASS_RATIO = 0.6
# 整卷里每道客观题的满分，与整卷交卷口径一致
OBJECTIVE_SCORE = 5.0
# 批改历史里的题干摘要长度
STEM_DIGEST_LEN = 120


def _max_score(question: Question) -> float:
    return float(question.score) if question.score is not None else DEFAULT_MAX_SCORE


def _raw_max_score(value: float | None) -> float:
    return float(value) if value is not None else DEFAULT_MAX_SCORE


def _user_name(user: User | None) -> str:
    if user is None:
        return "未知用户"
    return user.nickname or user.username


def _digest(text: str, limit: int = STEM_DIGEST_LEN) -> str:
    """把题干压成单行摘要，超长截断。"""
    flat = " ".join((text or "").split())
    return flat if len(flat) <= limit else f"{flat[:limit]}…"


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


def _figure_map(db: Session, question_ids: list[int]) -> dict[int, list[str]]:
    """批量取题目配图，按 sort_order 顺序聚合成 {题目 id: [图片 URL]}。"""
    if not question_ids:
        return {}
    rows = db.execute(
        select(QuestionFigure.question_id, QuestionFigure.url)
        .where(QuestionFigure.question_id.in_(question_ids))
        .order_by(QuestionFigure.sort_order, QuestionFigure.id)
    ).all()
    result: dict[int, list[str]] = {}
    for question_id, url in rows:
        result.setdefault(question_id, []).append(url)
    return result


def _apply_filters(stmt, question_type: int | None, keyword: str | None):
    """题型与关键字筛选：题型限 4/5/6，关键字模糊匹配题号或题干。"""
    if question_type is not None:
        stmt = stmt.where(Question.question_type == question_type)
    if keyword:
        like = f"%{keyword.strip()}%"
        stmt = stmt.where(or_(Question.code.like(like), Question.stem.like(like)))
    return stmt


def _paper_title(paper_record: PaperRecord | None) -> str | None:
    """整卷作答显示「年份-卷别」，练习作答不显示。"""
    if paper_record is None:
        return None
    if paper_record.year is not None and paper_record.paper:
        return f"{paper_record.year}-{paper_record.paper}"
    return paper_record.paper


def _apply_paper_filter(stmt, paper: str | None, paper_record_id: int | None):
    """按整卷筛选：paper 支持「2023-天津卷」或仅卷别名，paper_record_id 精确匹配。"""
    if paper:
        value = paper.strip()
        conditions = [PaperRecord.paper == value]
        head, _, tail = value.partition("-")
        if tail and head.isdigit():
            conditions.append(and_(PaperRecord.year == int(head), PaperRecord.paper == tail))
        stmt = stmt.where(or_(*conditions))
    if paper_record_id is not None:
        stmt = stmt.where(UserAnswer.paper_record_id == paper_record_id)
    return stmt


@router.get("/grading/pending", response_model=Page[PendingGradeItem], summary="待人工批改的解答题作答")
def list_pending_grades(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    question_type: int | None = Query(None, description="题型筛选：4 解答 / 5 证明 / 6 应用"),
    keyword: str | None = Query(None, description="模糊匹配题号或题干"),
    paper: str | None = Query(None, description="按整卷筛选，形如 2023-天津卷"),
    paper_record_id: int | None = Query(None, description="按整卷成绩记录筛选"),
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> Page[PendingGradeItem]:
    stmt = (
        select(UserAnswer, User, PaperRecord)
        .join(Question, UserAnswer.question_id == Question.id)
        .join(User, UserAnswer.user_id == User.id)
        .outerjoin(PaperRecord, UserAnswer.paper_record_id == PaperRecord.id)
        .where(Question.question_type.in_(SOLVE_TYPES), UserAnswer.reviewed_at.is_(None))
    )
    stmt = _apply_filters(stmt, question_type, keyword)
    stmt = _apply_paper_filter(stmt, paper, paper_record_id)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(
        stmt.options(selectinload(UserAnswer.question))
        .order_by(UserAnswer.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()
    question_ids = [record.question_id for record, _, _ in rows]
    ai_map = _ai_suggestions(db, question_ids)
    figures = _figure_map(db, question_ids)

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
            standard_answer=question.answer or "",
            analysis=question.analysis,
            figure_urls=figures.get(question.id, []),
            image_urls=record.image_urls or [],
            source="整卷" if record.paper_record_id is not None else "练习",
            paper_title=_paper_title(paper_record),
        )
        for record, student, paper_record in rows
        for question in [record.question]
    ]
    return Page[PendingGradeItem](items=items, total=total, page=page, page_size=page_size)


@router.get("/grading/history", response_model=Page[GradeHistoryItem], summary="已批改的解答题记录")
def list_graded_history(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    question_type: int | None = Query(None, description="题型筛选：4 解答 / 5 证明 / 6 应用"),
    keyword: str | None = Query(None, description="模糊匹配题号或题干"),
    paper: str | None = Query(None, description="按整卷筛选，形如 2023-天津卷"),
    paper_record_id: int | None = Query(None, description="按整卷成绩记录筛选"),
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> Page[GradeHistoryItem]:
    student = aliased(User)
    grader = aliased(User)
    stmt = (
        select(UserAnswer, Question, student, grader, PaperRecord)
        .join(Question, UserAnswer.question_id == Question.id)
        .join(student, UserAnswer.user_id == student.id)
        .outerjoin(grader, UserAnswer.grader_id == grader.id)
        .outerjoin(PaperRecord, UserAnswer.paper_record_id == PaperRecord.id)
        .where(Question.question_type.in_(SOLVE_TYPES), UserAnswer.reviewed_at.is_not(None))
    )
    stmt = _apply_filters(stmt, question_type, keyword)
    stmt = _apply_paper_filter(stmt, paper, paper_record_id)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(
        stmt.order_by(UserAnswer.reviewed_at.desc(), UserAnswer.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = [
        GradeHistoryItem(
            answer_id=record.id,
            question_id=question.id,
            question_code=question.code,
            stem=_digest(question.stem),
            student_name=_user_name(student_row),
            score=float(record.score or 0),
            max_score=_max_score(question),
            comment=record.comment,
            grader_name=_user_name(grader_row),
            reviewed_at=record.reviewed_at,
            image_urls=record.image_urls or [],
            source="整卷" if record.paper_record_id is not None else "练习",
            paper_title=_paper_title(paper_record),
        )
        for record, question, student_row, grader_row, paper_record in rows
    ]
    return Page[GradeHistoryItem](items=items, total=total, page=page, page_size=page_size)


@router.get("/grading/summary", response_model=GradeSummary, summary="批改台统计")
def grading_summary(
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> GradeSummary:
    base = (
        select(func.count())
        .select_from(UserAnswer)
        .join(Question, UserAnswer.question_id == Question.id)
        .where(Question.question_type.in_(SOLVE_TYPES))
    )
    pending_total = db.execute(base.where(UserAnswer.reviewed_at.is_(None))).scalar_one()
    # 待批改按来源拆分：整卷（限时模拟交卷）与单题练习
    exam_pending = db.execute(
        base.where(UserAnswer.reviewed_at.is_(None), UserAnswer.paper_record_id.is_not(None))
    ).scalar_one()
    practice_pending = db.execute(
        base.where(UserAnswer.reviewed_at.is_(None), UserAnswer.paper_record_id.is_(None))
    ).scalar_one()
    reviewed_total = db.execute(base.where(UserAnswer.reviewed_at.is_not(None))).scalar_one()
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    reviewed_today = db.execute(
        base.where(UserAnswer.reviewed_at.is_not(None), UserAnswer.reviewed_at >= today_start)
    ).scalar_one()

    # 平均得分率按已批改记录的 score / max_score 汇总，无数据返回 None
    rows = db.execute(
        select(UserAnswer.score, Question.score)
        .join(Question, UserAnswer.question_id == Question.id)
        .where(
            Question.question_type.in_(SOLVE_TYPES),
            UserAnswer.reviewed_at.is_not(None),
            UserAnswer.score.is_not(None),
        )
    ).all()
    earned = sum(float(score) for score, _ in rows)
    full = sum(_raw_max_score(max_score) for _, max_score in rows)
    average_score_rate = round(earned / full, 4) if full else None

    return GradeSummary(
        pending_total=pending_total,
        reviewed_total=reviewed_total,
        reviewed_today=reviewed_today,
        average_score_rate=average_score_rate,
        exam_pending=exam_pending,
        practice_pending=practice_pending,
    )


@router.get(
    "/grading/mine",
    response_model=MyGradeItem | None,
    summary="我在某题上最近一条教师批改",
)
def my_grade(
    question_id: int = Query(..., description="题目 id"),
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> MyGradeItem | None:
    row = db.execute(
        select(UserAnswer, Question, User)
        .join(Question, UserAnswer.question_id == Question.id)
        .outerjoin(User, UserAnswer.grader_id == User.id)
        .where(
            UserAnswer.user_id == user_id,
            UserAnswer.question_id == question_id,
            UserAnswer.reviewed_at.is_not(None),
        )
        .order_by(UserAnswer.reviewed_at.desc(), UserAnswer.id.desc())
        .limit(1)
    ).first()
    if row is None:
        return None
    record, question, grader = row
    return MyGradeItem(
        answer_id=record.id,
        question_id=question.id,
        score=float(record.score or 0),
        max_score=_max_score(question),
        comment=record.comment,
        grader_name=_user_name(grader),
        reviewed_at=record.reviewed_at,
        image_urls=record.image_urls or [],
    )


@router.get(
    "/grading/students",
    response_model=list[StudentScoreItem],
    summary="有整卷成绩的学生（教师查看学生成绩用）",
)
def list_students(
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
) -> list[StudentScoreItem]:
    rows = db.execute(
        select(
            User.id,
            User.username,
            User.nickname,
            func.count(PaperRecord.id).label("record_count"),
            func.max(PaperRecord.created_at).label("last_at"),
        )
        .join(PaperRecord, PaperRecord.user_id == User.id)
        .group_by(User.id, User.username, User.nickname)
        .order_by(func.max(PaperRecord.created_at).desc())
    ).all()

    # 待批改数：挂在整卷记录下、尚未批改的解答题
    pending_rows = db.execute(
        select(UserAnswer.user_id, func.count(UserAnswer.id))
        .join(Question, UserAnswer.question_id == Question.id)
        .where(
            UserAnswer.paper_record_id.is_not(None),
            UserAnswer.reviewed_at.is_(None),
            Question.question_type.in_(SOLVE_TYPES),
        )
        .group_by(UserAnswer.user_id)
    ).all()
    pending_map = {user_id: count for user_id, count in pending_rows}

    return [
        StudentScoreItem(
            user_id=row.id,
            name=row.nickname or row.username,
            username=row.username,
            record_count=row.record_count,
            pending_count=pending_map.get(row.id, 0),
            last_submitted_at=row.last_at,
        )
        for row in rows
    ]


@router.get(
    "/grading/students/{student_id}/records",
    response_model=list[ExamRecordOut],
    summary="某学生的整卷成绩列表",
)
def student_records(
    student_id: int,
    db: Session = Depends(get_db),
    teacher: User = Depends(require_teacher),
) -> list[ExamRecordOut]:
    records = db.execute(
        select(PaperRecord)
        .where(PaperRecord.user_id == student_id)
        .order_by(PaperRecord.id.desc())
    ).scalars().all()
    return [ExamRecordOut.model_validate(record) for record in records]


def _recalc_paper_score(db: Session, paper_record_id: int) -> float | None:
    """整卷得分 = 客观题得分 + 已批改主观题得分之和（未批改的主观题按 0 计）。"""
    paper = db.get(PaperRecord, paper_record_id)
    if paper is None:
        return None
    rows = db.execute(
        select(Question.question_type, Question.score, UserAnswer.score)
        .join(Question, UserAnswer.question_id == Question.id)
        .where(UserAnswer.paper_record_id == paper_record_id)
    ).all()
    earned = 0.0
    full = 0.0
    for question_type, question_score, answer_score in rows:
        if question_type in OBJECTIVE_TYPES:
            # 客观题与交卷时口径一致：固定按 5 分计满分
            earned += float(answer_score or 0)
            full += OBJECTIVE_SCORE
        else:
            # 解答题满分随批改一并计入，未批改按 0 分得
            full += _raw_max_score(question_score)
            if answer_score is not None:
                earned += float(answer_score)
    paper.score = round(earned, 1)
    paper.total_score = round(full, 1)
    return float(paper.score)


@router.post("/grading/{answer_id}", response_model=GradeResult, summary="教师人工批改")
def grade_answer(
    answer_id: int,
    payload: GradeIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_teacher),
) -> GradeResult:
    user_id = user.id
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

    # 整卷作答：把本题得分并入整卷成绩，学生端成绩记录随之更新
    paper_score: float | None = None
    if record.paper_record_id is not None:
        db.flush()
        paper_score = _recalc_paper_score(db, record.paper_record_id)

    db.commit()
    db.refresh(record)

    grader = db.get(User, user_id)
    return GradeResult(
        answer_id=record.id,
        score=float(record.score),
        comment=record.comment,
        grader_name=_user_name(grader) if grader is not None else "未知用户",
        reviewed_at=record.reviewed_at,
        paper_score=paper_score,
    )
