from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import ORMModel
from app.schemas.question import QuestionBrief

VERSION_KEYS = ("question", "answer", "analysis")


class AssembleSection(BaseModel):
    question_type: int
    count: int = Field(ge=0, le=30)
    score_per_question: float | None = Field(default=None, gt=0, le=30)


class AssembleRequest(BaseModel):
    title: str = "高三数学专题卷"
    subtitle: str | None = None
    stage: str | None = None
    duration: int | None = Field(default=None, ge=10, le=180)
    kp_ids: list[int] = []
    origins: list[str] = []
    year_from: int | None = None
    year_to: int | None = None
    paper: str | None = None
    difficulty_min: int | None = Field(default=None, ge=1, le=5)
    difficulty_max: int | None = Field(default=None, ge=1, le=5)
    sections: list[AssembleSection]


class AssembleDraftSection(BaseModel):
    question_type: int
    type_label: str
    score_per_question: float
    requested: int
    questions: list[QuestionBrief]


class AssembleDraft(BaseModel):
    title: str
    subtitle: str | None = None
    stage: str | None = None
    duration: int | None = None
    question_count: int
    total_score: float
    sections: list[AssembleDraftSection]
    warnings: list[str] = []
    config: dict


class PaperItemIn(BaseModel):
    question_id: int
    score: float | None = Field(default=None, ge=0, le=30)


class PaperCreate(BaseModel):
    title: str = Field(min_length=1, max_length=128)
    subtitle: str | None = None
    stage: str | None = None
    duration: int | None = Field(default=None, ge=10, le=180)
    items: list[PaperItemIn] = Field(min_length=1)
    config: dict | None = None


class PaperUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=128)
    subtitle: str | None = None
    stage: str | None = None
    duration: int | None = Field(default=None, ge=10, le=180)


class PaperItemUpdate(BaseModel):
    score: float = Field(ge=0, le=30)


class PaperQuestion(QuestionBrief):
    answer: str
    analysis: str | None = None
    board_content: str | None = None
    tips: str | None = None
    pitfalls: str | None = None
    summary: str | None = None


class PaperItemOut(ORMModel):
    id: int
    question_id: int
    question_type: int
    order_no: int
    score: float | None = None
    question: PaperQuestion


class RealPaperQuestion(QuestionBrief):
    answer: str
    analysis: str | None = None
    board_content: str | None = None
    tips: str | None = None
    pitfalls: str | None = None
    summary: str | None = None
    figure_urls: list[str] = []


class RealPaperSection(BaseModel):
    question_type: int
    type_label: str
    score: float
    has_score: bool
    items: list[RealPaperQuestion]


class RealPaperDetail(BaseModel):
    year: int
    paper: str | None = None
    title: str
    question_count: int
    total_score: float
    sections: list[RealPaperSection]


class PaperSummary(ORMModel):
    id: int
    title: str
    subtitle: str | None = None
    stage: str | None = None
    duration: int | None = None
    total_score: float
    question_count: int
    status: str
    created_at: datetime


class PaperDetail(PaperSummary):
    items: list[PaperItemOut] = []
    config: dict | None = None


class BlueprintColumn(BaseModel):
    question_type: int
    label: str


class BlueprintCell(BaseModel):
    question_type: int
    count: int = 0
    score: float = 0


class BlueprintRow(BaseModel):
    module_name: str
    total_count: int = 0
    total_score: float = 0
    cells: list[BlueprintCell] = []


class BlueprintItem(BaseModel):
    order_no: int
    question_id: int
    code: str
    type_label: str
    score: float | None = None
    difficulty: int
    module_name: str
    kp_names: list[str] = []


class BlueprintCheck(BaseModel):
    name: str
    expected: str
    actual: str
    passed: bool


class PaperBlueprint(BaseModel):
    paper_id: int
    title: str
    question_count: int
    total_score: float
    columns: list[BlueprintColumn] = []
    rows: list[BlueprintRow] = []
    items: list[BlueprintItem] = []
    checks: list[BlueprintCheck] = []
    warnings: list[str] = []


class AnswerSheetBlock(BaseModel):
    """答题卡某一客观题板块：题量与每题分值。"""

    count: int = 0
    score: float | None = None


class AnswerSheetSpec(BaseModel):
    """按试卷生成的答题卡版式参数（前端据此绘制 A3 两页）。"""

    paper_id: int
    title: str
    subtitle: str | None = None
    duration: int | None = None
    total_score: float = 0
    single: AnswerSheetBlock = AnswerSheetBlock()
    multi: AnswerSheetBlock = AnswerSheetBlock()
    blank: AnswerSheetBlock = AnswerSheetBlock()
    # 各解答题分值，按试卷中的先后顺序
    solve_scores: list[float] = []
    # 题型呈现顺序：single / multi / blank / solve
    order: list[str] = []
    warnings: list[str] = []
