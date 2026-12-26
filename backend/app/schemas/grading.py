"""教师人工批改：待批改队列与评分结果的数据结构。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class PendingGradeItem(BaseModel):
    """一条待人工批改的解答题作答。"""

    answer_id: int
    question_id: int
    question_code: str
    stem: str
    question_type: int
    type_label: str
    # 该题满分（题目未标注时按 10 分计）
    max_score: float
    user_answer: str | None = None
    student_name: str
    created_at: datetime
    # 该题最新一条 AI 批改建议（content_audit 中 source="ai" 的 output），没有则为 None
    ai_suggestion: str | None = None
    ai_score: float | None = None


class GradeIn(BaseModel):
    """教师提交的分数与评语。"""

    score: float = Field(description="得分，范围 0 到该题满分")
    comment: str | None = Field(default=None, max_length=2000)


class GradeResult(BaseModel):
    """批改结果。"""

    answer_id: int
    score: float
    comment: str | None = None
    grader_name: str
    reviewed_at: datetime
