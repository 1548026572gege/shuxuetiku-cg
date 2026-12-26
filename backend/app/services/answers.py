"""作答落库：自动判分 + 错题自动收录，供练习与整卷模拟共用。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.learning import UserAnswer, WrongQuestion
from app.models.question import Question
from app.services.judge import judge_answer


def submit_answer(
    db: Session,
    user_id: int,
    question: Question,
    answer: str | None,
    self_assessment: bool | None = None,
    mode: str = "practice",
    duration: int | None = None,
) -> tuple[UserAnswer, bool | None, bool]:
    """写入一条作答记录。

    返回 (作答记录, 最终判定, 是否新收录/更新了错题)。最终判定为 None 表示未判分。
    只 flush 不 commit，事务由调用方统一提交。
    """
    judged = judge_answer(question.question_type, question.answer, answer)
    final = judged if judged is not None else self_assessment

    record = UserAnswer(
        user_id=user_id,
        question_id=question.id,
        answer=answer,
        is_correct=bool(final),
        duration=duration,
        mode=mode,
    )
    db.add(record)

    auto_collected = False
    if final is not None:
        wrong = db.execute(
            select(WrongQuestion).where(
                WrongQuestion.user_id == user_id, WrongQuestion.question_id == question.id
            )
        ).scalars().first()
        if final is False:
            if wrong is None:
                wrong = WrongQuestion(user_id=user_id, question_id=question.id, reason="自动收录")
                db.add(wrong)
            wrong.last_answered_at = datetime.now()
            auto_collected = True
        elif wrong is not None:
            wrong.last_answered_at = datetime.now()

    db.flush()
    return record, final, auto_collected
