from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel


class ExamAnswerItem(BaseModel):
    question_id: int
    answer: str | None = None


class ExamSubmit(BaseModel):
    year: int
    paper: str = Field(min_length=1, max_length=64)
    duration: int = Field(ge=1, description="实际用时（秒）")
    answers: list[ExamAnswerItem] = []


class ExamResultItem(BaseModel):
    question_id: int
    code: str
    question_type: int
    is_correct: bool | None = None
    user_answer: str | None = None
    standard_answer: str | None = None
    score: float = 0
    earned: float = 0


class ExamResult(BaseModel):
    record_id: int
    score: float
    total_score: float
    correct_count: int
    objective_count: int
    subjective_count: int
    wrong_collected: int
    duration: int
    results: list[ExamResultItem]


class ExamRecordOut(ORMModel):
    id: int
    year: int | None = None
    paper: str | None = None
    score: float | None = None
    total_score: float | None = None
    duration: int | None = None
    created_at: datetime


class ExamDetailItem(BaseModel):
    """成绩详情里的单题：作答原文 + 得分 + 批改意见。"""

    answer_id: int
    question_id: int
    code: str
    question_type: int
    type_label: str
    stem: str
    user_answer: str | None = None
    standard_answer: str | None = None
    analysis: str | None = None
    is_correct: bool | None = None
    # 得分为空表示解答题尚未批改
    score: float | None = None
    max_score: float = 0
    # auto 自动判分 / pending 待批改 / graded 已批改
    status: str
    comment: str | None = None
    grader_name: str | None = None
    reviewed_at: datetime | None = None
    image_urls: list[str] = []


class ExamDetailOut(BaseModel):
    record: ExamRecordOut
    objective_count: int
    correct_count: int
    graded_count: int
    pending_count: int
    items: list[ExamDetailItem]
