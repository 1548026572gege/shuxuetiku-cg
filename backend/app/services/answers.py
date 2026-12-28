"""作答落库：自动判分 + 错题自动收录，供练习与整卷模拟共用。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.learning import UserAnswer, WrongQuestion
from app.models.question import Question
from app.services import tracing
from app.services.judge import judge_answer
from app.services.review import apply_review_result, schedule_new


def collect_wrong_question(
    db: Session, user_id: int, question_id: int, reason: str = "自动收录"
) -> WrongQuestion:
    """把题目收录进该学生的错题本，已存在则返回原记录。

    与自动判分共用同一套收录口径（`schedule_new` 安排首次复习），只 flush 不 commit。
    """
    wrong = db.execute(
        select(WrongQuestion).where(
            WrongQuestion.user_id == user_id, WrongQuestion.question_id == question_id
        )
    ).scalars().first()
    if wrong is not None:
        return wrong
    wrong = WrongQuestion(user_id=user_id, question_id=question_id, reason=reason)
    schedule_new(wrong)
    db.add(wrong)
    db.flush()
    return wrong


def submit_answer(
    db: Session,
    user_id: int,
    question: Question,
    answer: str | None,
    self_assessment: bool | None = None,
    mode: str = "practice",
    duration: int | None = None,
    image_urls: list[str] | None = None,
    track: bool = True,
) -> tuple[UserAnswer, bool | None, bool, WrongQuestion | None]:
    """写入一条作答记录。

    返回 (作答记录, 最终判定, 是否新收录/更新了错题, 错题记录)。最终判定为 None 表示未判分。
    `mode="review"` 时按 1/3/7/15 天规则推进或重置复习计划。
    `image_urls` 为解答题作答图片的相对 URL 列表（无图存空数组）。
    `track=False` 关闭知识追踪（整卷交卷统一在写回 is_correct 后自行调用，避免重复计入）。
    只 flush 不 commit，事务由调用方统一提交。
    """
    judged = judge_answer(question.question_type, question.answer, answer)
    # 解答/证明/应用题（4/5/6）不再由学生自评直接给分：练习模式统一留待教师批改，
    # 仅错题复习模式保留自评，用于推进 1/3/7/15 天复习计划。
    if question.question_type in (4, 5, 6) and mode != "review":
        self_assessment = None
    final = judged if judged is not None else self_assessment

    record = UserAnswer(
        user_id=user_id,
        question_id=question.id,
        answer=answer,
        is_correct=final,
        duration=duration,
        mode=mode,
        image_urls=image_urls or [],
    )
    db.add(record)

    auto_collected = False
    wrong: WrongQuestion | None = None
    if final is not None:
        wrong = db.execute(
            select(WrongQuestion).where(
                WrongQuestion.user_id == user_id, WrongQuestion.question_id == question.id
            )
        ).scalars().first()
        if final is False and wrong is None:
            wrong = WrongQuestion(user_id=user_id, question_id=question.id, reason="自动收录")
            schedule_new(wrong)
            db.add(wrong)
            auto_collected = True

        if wrong is not None:
            if mode == "review":
                apply_review_result(wrong, final)
            else:
                wrong.last_answered_at = datetime.now()
                auto_collected = auto_collected or final is False

    db.flush()
    # 知识追踪：已判分的作答按 level3 考点更新掌握概率（随本次事务一起提交）
    if track and final is not None:
        tracing.apply_answer(db, user_id, question, final)
    return record, final, auto_collected, wrong
