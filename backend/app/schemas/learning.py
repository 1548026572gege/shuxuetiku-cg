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
