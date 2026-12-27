from __future__ import annotations

from datetime import date, datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel
from app.schemas.question import QuestionBrief


class AnswerCreate(BaseModel):
    question_id: int
    answer: str | None = None
    # 客观题由服务端判分；该字段仅用于主观题的学生自评
    is_correct: bool | None = None
    duration: int | None = None
    mode: str = "practice"
    # 解答题作答图片（先上传换 URL，最多 3 张）
    image_urls: list[str] | None = None


class AnswerOut(ORMModel):
    id: int
    question_id: int
    answer: str | None = None
    is_correct: bool | None = None
    duration: int | None = None
    mode: str
    created_at: datetime
    # 本次作答是否由服务端判定、是否因此自动收录进错题本
    auto_judged: bool = False
    auto_collected: bool = False
    # 错题复习模式下的复习进度
    review_stage: int | None = None
    next_review_at: datetime | None = None


class AnswerHistoryItem(BaseModel):
    """作答历史条目：作答 + 题目摘要 + 得分与评语。"""

    id: int
    question_id: int
    question_code: str
    question_type: int
    type_label: str
    # 题干摘要（超长截断）
    stem: str
    answer: str | None = None
    standard_answer: str | None = None
    is_correct: bool | None = None
    # 得分为空表示解答题尚未批改；max_score 为本题满分
    score: float | None = None
    max_score: float
    comment: str | None = None
    mode: str
    duration: int | None = None
    created_at: datetime


class WrongQuestionCreate(BaseModel):
    question_id: int
    reason: str | None = None


class WrongQuestionUpdate(BaseModel):
    reason: str | None = None
    mastery: int | None = Field(default=None, ge=0, le=2)
    retry: bool = False


class WrongQuestionOut(ORMModel):
    id: int
    question_id: int
    reason: str | None = None
    retry_count: int
    mastery: int
    review_stage: int = 0
    next_review_at: datetime | None = None
    due: bool = False
    last_answered_at: datetime | None = None
    created_at: datetime
    question: QuestionBrief


class FavoriteCreate(BaseModel):
    question_id: int
    note: str | None = None


class FavoriteUpdate(BaseModel):
    note: str | None = None


class FavoriteOut(ORMModel):
    id: int
    question_id: int
    note: str | None = None
    created_at: datetime
    question: QuestionBrief


class StudyPlanCreate(BaseModel):
    title: str
    stage: str | None = None
    target_score: int | None = None
    start_date: date | None = None
    end_date: date | None = None
    daily_goal: int | None = None


class StudyPlanOut(ORMModel):
    id: int
    title: str
    stage: str | None = None
    target_score: int | None = None
    start_date: date | None = None
    end_date: date | None = None
    daily_goal: int | None = None
    progress: int
    status: str
    created_at: datetime


class MasteryItem(BaseModel):
    kp_id: int
    kp_name: str
    module_name: str | None = None
    total: int
    mastered: int
    rate: float


class StatsOverview(BaseModel):
    answered_total: int
    correct_total: int
    correct_rate: float
    wrong_total: int
    wrong_unmastered: int
    favorite_total: int
    mastery: list[MasteryItem]
    recent_answers: list[AnswerOut]


class WeakPointItem(BaseModel):
    """薄弱点：单个 level3 考点的作答正确率与未掌握错题。"""

    kp_id: int
    kp_name: str
    module_name: str | None = None
    attempts: int
    correct: int
    # 正确率按 0—1 返回，无作答时为空
    rate: float | None = None
    wrong_unmastered: int
    weak_score: float


class WeakPointList(BaseModel):
    items: list[WeakPointItem]
    total: int


class LiteracyItem(BaseModel):
    """能力维度：按考点素养标注汇总。"""

    name: str
    attempts: int
    correct: int
    rate: float | None = None
    wrong_unmastered: int
    # 强 / 中 / 弱 / 未测
    level: str


class LiteracyList(BaseModel):
    items: list[LiteracyItem]
