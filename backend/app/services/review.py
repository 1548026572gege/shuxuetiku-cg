"""错题间隔复习：1 / 3 / 7 / 15 天四个阶段。

复习阶段 `review_stage` 表示已答对的复习次数：
- 0：新错题，1 天后第一次复习；
- 答对一次后进入下一阶段，间隔依次为 3、7、15 天；
- 四次全部答对（stage=4）视为已掌握，不再安排复习；
- 任何一次答错都重置回第一阶段。
"""

from __future__ import annotations

from datetime import datetime, timedelta

from app.models.learning import WrongQuestion

REVIEW_INTERVALS = (1, 3, 7, 15)


def schedule_new(wrong: WrongQuestion) -> None:
    wrong.review_stage = 0
    wrong.mastery = 0
    wrong.next_review_at = datetime.now() + timedelta(days=REVIEW_INTERVALS[0])


def apply_review_result(wrong: WrongQuestion, correct: bool) -> None:
    wrong.retry_count += 1
    wrong.last_answered_at = datetime.now()
    if not correct:
        schedule_new(wrong)
        return

    wrong.review_stage += 1
    if wrong.review_stage >= len(REVIEW_INTERVALS):
        wrong.review_stage = len(REVIEW_INTERVALS)
        wrong.mastery = 2
        wrong.next_review_at = None
    else:
        wrong.mastery = 1
        wrong.next_review_at = datetime.now() + timedelta(days=REVIEW_INTERVALS[wrong.review_stage])
