"""数据看板与运营指标统计（只读）。

统计口径：
- 题库规模只统计已发布题目（`question.status = 2`），与首页题量、质量看板一致；
- 「近 N 日」按自然日计（含今日），趋势缺失日期补 0；
- 使用指标取全站记录：7 日正确率 = 近 7 日客观作答（`is_correct` 非空）中答对的比例；
- 未掌握错题按 `wrong_question.mastery < 2` 计（0 未掌握、1 复习中）；
- 待批改 = 解答题（题型 4/5/6）尚无 `reviewed_at` 的作答；待审核 = `content_audit.status = pending`；
- AI 已配置用户 = `user_ai_setting` 中已填 API Key 的账号数；
- 全部走聚合 SQL（count/avg/group by），不遍历全表，也不写入任何业务数据。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.models.ai import UserAiSetting
from app.models.classroom import Assignment, AssignmentSubmission, ClassGroup
from app.models.content import ContentAudit
from app.models.importer import ImportBatch
from app.models.knowledge import KnowledgePoint
from app.models.learning import Favorite, PaperRecord, User, UserAnswer, WrongQuestion
from app.models.question import Question, QuestionFigure

# 已发布状态，与 constants.QUESTION_STATUS 对应
PUBLISHED = 2
# 解答题题型：与批改台的待批改口径保持一致
SOLVE_TYPES = (4, 5, 6)
# 错题里未掌握（含复习中）的上界：mastery < 2
MASTERY_UNMASTERED_MAX = 2
# 内容审核待审状态
AUDIT_PENDING = "pending"
# 近 N 日默认值，与接口参数上下限一致
TREND_DAYS_DEFAULT = 14
TREND_DAYS_MIN = 7
TREND_DAYS_MAX = 90
# Top 榜默认条数，与接口参数上下限一致
TOP_LIMIT_DEFAULT = 10
TOP_LIMIT_MIN = 1
TOP_LIMIT_MAX = 30


def _day_start(offset_days: int = 0) -> datetime:
    """取本地时间今天零点往前推 offset_days 的那一天零点。"""
    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    return today - timedelta(days=offset_days)


def _count(db: Session, stmt) -> int:
    """统一取单值计数，空结果按 0 处理。"""
    return int(db.execute(stmt).scalar_one() or 0)


def _ratio(dividend: int | float | None, divisor: int | float | None) -> float | None:
    """算占比并保留 4 位；分母为 0 时返回 None，前端显示占位。"""
    if not divisor:
        return None
    return round(float(dividend or 0) / float(divisor), 4)


def _bank_stats(db: Session) -> dict:
    """题库规模：总题量、真题/变式母题、考点数、配图覆盖率与难度分布。"""
    question_total = _count(
        db, select(func.count(Question.id)).where(Question.status == PUBLISHED)
    )
    origin_rows = db.execute(
        select(Question.origin, func.count())
        .where(Question.status == PUBLISHED)
        .group_by(Question.origin)
    ).all()
    origins = {origin: count for origin, count in origin_rows}
    # 变式与母题合并为一类，口径与首页「母题变式」入口一致
    variant_total = int(origins.get("变式", 0) + origins.get("母题", 0))
    kp_total = _count(db, select(func.count(KnowledgePoint.id)))

    with_figure = _count(
        db,
        select(func.count(func.distinct(QuestionFigure.question_id)))
        .join(Question, Question.id == QuestionFigure.question_id)
        .where(Question.status == PUBLISHED),
    )

    difficulty_rows = db.execute(
        select(Question.difficulty, func.count())
        .where(Question.status == PUBLISHED)
        .group_by(Question.difficulty)
    ).all()
    difficulty_counts = {level: count for level, count in difficulty_rows}

    return {
        "question_total": question_total,
        "real_total": int(origins.get("真题", 0)),
        "variant_total": variant_total,
        "kp_total": kp_total,
        "figure_ratio": _ratio(with_figure, question_total) or 0.0,
        "difficulty_dist": [
            {"difficulty": level, "count": int(difficulty_counts.get(level, 0))}
            for level in range(1, 6)
        ],
    }


def _usage_stats(db: Session) -> dict:
    """学习使用：用户与作答规模、7 日活跃与正确率、错题/收藏、模拟考试与待办、AI 配置。"""
    start_7d = _day_start(TREND_DAYS_MIN - 1)

    user_total = _count(db, select(func.count(User.id)))
    answers_total = _count(db, select(func.count(UserAnswer.id)))
    answers_7d = _count(
        db,
        select(func.count(UserAnswer.id)).where(UserAnswer.created_at >= start_7d),
    )
    active_users_7d = _count(
        db,
        select(func.count(func.distinct(UserAnswer.user_id))).where(
            UserAnswer.created_at >= start_7d
        ),
    )
    # 正确率只统计有对错的客观作答，解答题待批改时 is_correct 为空
    correct_7d, sample_7d = db.execute(
        select(
            func.sum(case((UserAnswer.is_correct.is_(True), 1), else_=0)),
            func.count(),
        ).where(UserAnswer.created_at >= start_7d, UserAnswer.is_correct.is_not(None))
    ).one()

    wrong_unmastered = _count(
        db,
        select(func.count(WrongQuestion.id)).where(
            WrongQuestion.mastery < MASTERY_UNMASTERED_MAX
        ),
    )
    favorites_total = _count(db, select(func.count(Favorite.id)))

    exam_records_total, exam_avg_score = db.execute(
        select(func.count(PaperRecord.id), func.avg(PaperRecord.score))
    ).one()

    pending_grading = _count(
        db,
        select(func.count(UserAnswer.id))
        .join(Question, Question.id == UserAnswer.question_id)
        .where(
            Question.question_type.in_(SOLVE_TYPES),
            UserAnswer.reviewed_at.is_(None),
        ),
    )
    pending_audit = _count(
        db,
        select(func.count(ContentAudit.id)).where(ContentAudit.status == AUDIT_PENDING),
    )
    ai_users = _count(
        db,
        select(func.count(UserAiSetting.id)).where(
            UserAiSetting.api_key.is_not(None), UserAiSetting.api_key != ""
        ),
    )

    return {
        "user_total": user_total,
        "active_users_7d": active_users_7d,
        "answers_total": answers_total,
        "answers_7d": answers_7d,
        "correct_rate_7d": _ratio(correct_7d, sample_7d),
        "wrong_unmastered": wrong_unmastered,
        "favorites_total": favorites_total,
        "exam_records_total": int(exam_records_total or 0),
        "exam_avg_score": round(float(exam_avg_score), 2) if exam_avg_score is not None else None,
        "pending_grading": pending_grading,
        "pending_audit": pending_audit,
        "ai_users": ai_users,
    }


def _ops_stats(db: Session) -> dict:
    """今日运营：今日新增与活跃、班级作业提交量与导入批次。"""
    today_start = _day_start()
    return {
        "today_new_users": _count(
            db, select(func.count(User.id)).where(User.created_at >= today_start)
        ),
        "today_answers": _count(
            db,
            select(func.count(UserAnswer.id)).where(UserAnswer.created_at >= today_start),
        ),
        "today_active_users": _count(
            db,
            select(func.count(func.distinct(UserAnswer.user_id))).where(
                UserAnswer.created_at >= today_start
            ),
        ),
        "class_total": _count(db, select(func.count(ClassGroup.id))),
        "assignment_total": _count(db, select(func.count(Assignment.id))),
        "submission_total": _count(db, select(func.count(AssignmentSubmission.id))),
        "import_batches": _count(db, select(func.count(ImportBatch.id))),
    }


def overview(db: Session) -> dict:
    """数据看板第一屏到第三屏的数据：题库规模、学习使用与今日运营。"""
    return {
        "bank": _bank_stats(db),
        "usage": _usage_stats(db),
        "ops": _ops_stats(db),
    }


def trends(db: Session, days: int = TREND_DAYS_DEFAULT) -> dict:
    """近 N 日趋势：作答量（附答对数）、新增用户、模拟考试次数，按自然日补零。"""
    days = max(TREND_DAYS_MIN, min(TREND_DAYS_MAX, int(days)))
    start = _day_start(days - 1)
    # 序列首尾固定，便于前端直接按位置画柱
    day_list = [(start + timedelta(days=index)).date() for index in range(days)]

    answer_date = func.date(UserAnswer.created_at)
    answer_rows = db.execute(
        select(
            answer_date,
            func.count(),
            func.sum(case((UserAnswer.is_correct.is_(True), 1), else_=0)),
        )
        .where(UserAnswer.created_at >= start)
        .group_by(answer_date)
    ).all()
    answer_map = {
        str(day)[:10]: (int(count), int(correct or 0)) for day, count, correct in answer_rows
    }

    user_date = func.date(User.created_at)
    user_rows = db.execute(
        select(user_date, func.count())
        .where(User.created_at >= start)
        .group_by(user_date)
    ).all()
    user_map = {str(day)[:10]: int(count) for day, count in user_rows}

    exam_date = func.date(PaperRecord.created_at)
    exam_rows = db.execute(
        select(exam_date, func.count())
        .where(PaperRecord.created_at >= start)
        .group_by(exam_date)
    ).all()
    exam_map = {str(day)[:10]: int(count) for day, count in exam_rows}

    def points(source: dict, with_correct: bool) -> list[dict]:
        rows: list[dict] = []
        for day in day_list:
            key = day.isoformat()
            if with_correct:
                count, correct = source.get(key, (0, 0))
                rows.append({"date": key, "count": int(count), "correct": int(correct)})
            else:
                rows.append({"date": key, "count": int(source.get(key, 0))})
        return rows

    return {
        "days": days,
        "answer_series": points(answer_map, True),
        "user_series": points(user_map, False),
        "exam_series": points(exam_map, False),
    }


def top_lists(db: Session, limit: int = TOP_LIMIT_DEFAULT) -> dict:
    """Top 榜：年份题量、卷别题量、高频考点（含正确率）与错题最多的题。"""
    limit = max(TOP_LIMIT_MIN, min(TOP_LIMIT_MAX, int(limit)))

    year_rows = db.execute(
        select(Question.year, func.count().label("count"))
        .where(Question.status == PUBLISHED, Question.year.is_not(None))
        .group_by(Question.year)
        .order_by(func.count().desc(), Question.year.asc())
        .limit(limit)
    ).all()
    paper_rows = db.execute(
        select(Question.paper, func.count().label("count"))
        .where(Question.status == PUBLISHED, Question.paper.is_not(None))
        .group_by(Question.paper)
        .order_by(func.count().desc(), Question.paper.asc())
        .limit(limit)
    ).all()

    kp_rows = db.execute(
        select(KnowledgePoint.id, KnowledgePoint.name, func.count(Question.id).label("count"))
        .join(Question, Question.primary_kp_id == KnowledgePoint.id)
        .where(Question.status == PUBLISHED)
        .group_by(KnowledgePoint.id, KnowledgePoint.name)
        .order_by(func.count(Question.id).desc(), KnowledgePoint.id.asc())
        .limit(limit)
    ).all()
    kp_ids = [row[0] for row in kp_rows]
    accuracy: dict[int, tuple[int, int]] = {}
    if kp_ids:
        # 这些考点的客观作答样本与答对数，一次聚合取回
        acc_rows = db.execute(
            select(
                Question.primary_kp_id,
                func.count(),
                func.sum(case((UserAnswer.is_correct.is_(True), 1), else_=0)),
            )
            .join(UserAnswer, UserAnswer.question_id == Question.id)
            .where(
                Question.status == PUBLISHED,
                Question.primary_kp_id.in_(kp_ids),
                UserAnswer.is_correct.is_not(None),
            )
            .group_by(Question.primary_kp_id)
        ).all()
        accuracy = {kp_id: (int(sample), int(correct or 0)) for kp_id, sample, correct in acc_rows}

    kp_top: list[dict] = []
    for kp_id, name, count in kp_rows:
        sample, correct = accuracy.get(kp_id, (0, 0))
        kp_top.append(
            {
                "id": kp_id,
                "name": name,
                "count": int(count),
                # 该考点客观作答的实测正确率，样本为空时返回 null
                "correct_rate": _ratio(correct, sample),
            }
        )

    wrong_rows = db.execute(
        select(WrongQuestion.question_id, Question.code, func.count().label("wrong_count"))
        .join(Question, Question.id == WrongQuestion.question_id)
        .group_by(WrongQuestion.question_id, Question.code)
        .order_by(func.count().desc(), WrongQuestion.question_id.asc())
        .limit(limit)
    ).all()

    return {
        "year_top": [{"year": year, "count": int(count)} for year, count in year_rows],
        "paper_top": [{"paper": paper, "count": int(count)} for paper, count in paper_rows],
        "kp_top": kp_top,
        "wrong_top": [
            {"question_id": question_id, "code": code, "wrong_count": int(wrong_count)}
            for question_id, code, wrong_count in wrong_rows
        ],
    }
