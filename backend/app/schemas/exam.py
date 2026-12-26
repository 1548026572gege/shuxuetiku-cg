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
