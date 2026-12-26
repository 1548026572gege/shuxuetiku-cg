from __future__ import annotations

from pydantic import BaseModel

from app.schemas.quality import DifficultyBucket


class BankStats(BaseModel):
    """题库规模：总题量、真题与变式母题、考点数、配图覆盖率与难度分布。"""

    question_total: int
    real_total: int
    # 母题 + 变式合计
    variant_total: int
    kp_total: int
    # 配图覆盖率 0—1
    figure_ratio: float
    difficulty_dist: list[DifficultyBucket]


class UsageStats(BaseModel):
    """学习使用：用户与作答规模、7 日活跃与正确率、错题收藏、模拟考试与待办。"""

    user_total: int
    active_users_7d: int
    answers_total: int
    answers_7d: int
    # 近 7 日客观作答正确率 0—1，无样本时为 None
    correct_rate_7d: float | None = None
    # 未掌握错题（含复习中）
    wrong_unmastered: int
    favorites_total: int
    exam_records_total: int
    # 模拟考试平均分，无记录时为 None
    exam_avg_score: float | None = None
    # 解答题待批改
    pending_grading: int
    # 待审核内容
    pending_audit: int
    # 已配置 API Key 的用户数
    ai_users: int


class OpsStats(BaseModel):
    """今日运营：今日新增与活跃、班级作业提交量与导入批次。"""

    today_new_users: int
    today_answers: int
    today_active_users: int
    class_total: int
    assignment_total: int
    submission_total: int
    import_batches: int


class AnalyticsOverview(BaseModel):
    """数据看板概况：三组指标一次返回。"""

    bank: BankStats
    usage: UsageStats
    ops: OpsStats


class TrendPoint(BaseModel):
    """趋势的一日：日期（YYYY-MM-DD）与数量，作答序列附带答对数。"""

    date: str
    count: int
    # 仅作答序列使用，其余序列恒为 0
    correct: int = 0


class TrendsOut(BaseModel):
    """近 N 日趋势：作答量、新增用户与模拟考试次数。"""

    days: int
    answer_series: list[TrendPoint]
    user_series: list[TrendPoint]
    exam_series: list[TrendPoint]


class YearTopItem(BaseModel):
    """年份题量 Top 的一项。"""

    year: int
    count: int


class PaperTopItem(BaseModel):
    """卷别题量 Top 的一项。"""

    paper: str
    count: int


class KpTopItem(BaseModel):
    """高频考点 Top 的一项，附该考点的实测正确率。"""

    id: int
    name: str
    count: int
    # 客观作答实测正确率 0—1，无样本时为 None
    correct_rate: float | None = None


class WrongTopItem(BaseModel):
    """错题最多 Top 的一项，question_id 用于跳题目详情。"""

    question_id: int
    code: str
    wrong_count: int


class TopListsOut(BaseModel):
    """Top 榜：年份、卷别、考点与错题四张榜。"""

    year_top: list[YearTopItem]
    paper_top: list[PaperTopItem]
    kp_top: list[KpTopItem]
    wrong_top: list[WrongTopItem]
