from __future__ import annotations

from pydantic import BaseModel, Field


class DifficultyBucket(BaseModel):
    """难度分布的一项：1—5 级各自的题量。"""

    difficulty: int
    count: int


class TypeBucket(BaseModel):
    """题型分布的一项：题型编号、中文名与题量。"""

    question_type: int
    label: str
    count: int


class YearCoverage(BaseModel):
    """年份覆盖：起止年份、有题年份与区间内空档年份。"""

    min: int | None = None
    max: int | None = None
    years: list[int] = []
    empty_years: list[int] = []


class FigureCoverage(BaseModel):
    """配图覆盖：有配图的题数与占比（0—1）。"""

    with_figure: int
    ratio: float


class AnswerStats(BaseModel):
    """作答样本：有客观作答的题数、样本达标的题数。"""

    answered_questions: int
    measured_questions: int


class MachineableStats(BaseModel):
    """客观题可机判率：判分逻辑能自动判对错的题数与占比（0—1）。"""

    objective_total: int
    machineable: int
    unmachineable: int
    ratio: float


class OverviewOut(BaseModel):
    question_total: int
    difficulty_dist: list[DifficultyBucket]
    type_dist: list[TypeBucket]
    year_coverage: YearCoverage
    figure_coverage: FigureCoverage
    answer_missing: int
    analysis_missing: int
    kp_unlinked: int
    answer_stats: AnswerStats
    answer_machineable: MachineableStats


class IssueItem(BaseModel):
    """异常清单的一条：题干只给摘要，点链接进题目详情处理。"""

    question_id: int
    code: str
    stem_excerpt: str
    reason: str


class IssuePage(BaseModel):
    items: list[IssueItem]
    total: int
    page: int
    page_size: int


class DifficultySuggestionOut(BaseModel):
    """难度建议：实测正确率对应 1—5 的建议难度。"""

    question_id: int
    code: str
    current: int
    suggested: int
    # 实测正确率 0—1
    accuracy: float
    # 客观作答样本数
    sample: int


class CalibrateIn(BaseModel):
    question_ids: list[int] = Field(min_length=1, max_length=200, description="待校准题目，最多 200 道")
    # 默认只预览：为 true 时不写库
    dry_run: bool = True


class CalibrateChange(BaseModel):
    question_id: int
    code: str
    old: int
    new: int


class CalibrateOut(BaseModel):
    # 实际写入的题数；dry_run=true 时恒为 0，只返回 changes 预览
    updated: int
    # 不存在、未发布、样本不足或难度无需调整的题数
    skipped: int
    changes: list[CalibrateChange]
