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
    # 学生上传的作答图片（看图给分），无图时为空数组
    image_urls: list[str] = []
    # 该题最新一条 AI 批改建议（content_audit 中 source="ai" 的 output），没有则为 None
    ai_suggestion: str | None = None
    ai_score: float | None = None
    # 批改时对照用：参考答案、解析（可空）与题目配图
    standard_answer: str = ""
    analysis: str | None = None
    figure_urls: list[str] = []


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


class GradeHistoryItem(BaseModel):
    """一条已批改的解答题记录（批改历史列表用）。"""

    answer_id: int
    question_id: int
    question_code: str
    # 题干摘要，由后端截断（最多 120 字）
    stem: str
    student_name: str
    score: float
    max_score: float
    comment: str | None = None
    grader_name: str
    reviewed_at: datetime
    # 该次作答的图片，无图时为空数组
    image_urls: list[str] = []


class GradeSummary(BaseModel):
    """批改台统计条。"""

    pending_total: int
    reviewed_total: int
    reviewed_today: int
    # 已批改记录的平均得分率（0—1），无数据时为 None
    average_score_rate: float | None = None


class MyGradeItem(BaseModel):
    """当前学生在某道题上最近一条教师批改记录。"""

    answer_id: int
    question_id: int
    score: float
    max_score: float
    comment: str | None = None
    grader_name: str
    reviewed_at: datetime
    # 本次作答上传的图片，无图时为空数组
    image_urls: list[str] = []
