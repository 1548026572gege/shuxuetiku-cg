from __future__ import annotations

from pydantic import computed_field

from app.core.constants import DIFFICULTY_LABELS, ORIGINS, QUESTION_TYPES, STAGES, label
from app.schemas.common import ORMModel


class TagOut(ORMModel):
    id: int
    name: str
    category: str | None = None


class KnowledgePointBrief(ORMModel):
    id: int
    name: str
    level: int


class QuestionBrief(ORMModel):
    id: int
    code: str
    origin: str
    stem: str
    options: list[dict] | None = None
    question_type: int
    difficulty: int
    year: int | None = None
    paper: str | None = None
    region: str | None = None
    stage: str | None = None
    score: float | None = None
    duration: int | None = None
    status: int = 2
    # 所属学校：为空表示公共题库，非空表示校本题库的私有题目
    school_id: int | None = None
    primary_kp: KnowledgePointBrief | None = None
    tags: list[TagOut] = []

    @computed_field
    @property
    def type_label(self) -> str:
        return label(QUESTION_TYPES, self.question_type)

    @computed_field
    @property
    def difficulty_label(self) -> str:
        return label(DIFFICULTY_LABELS, self.difficulty)

    @computed_field
    @property
    def source_label(self) -> str:
        parts = [str(p) for p in (self.year, self.paper) if p]
        if self.origin in ORIGINS and self.origin != "真题":
            parts.append(self.origin)
        return " · ".join(parts) or (self.origin or "未标注")


class RelatedQuestion(ORMModel):
    id: int
    code: str
    origin: str
    stem: str
    difficulty: int
    relation_type: str
    change_point: str | None = None
    note: str | None = None

    @computed_field
    @property
    def difficulty_label(self) -> str:
        return label(DIFFICULTY_LABELS, self.difficulty)


class QuestionDetail(QuestionBrief):
    answer: str
    analysis: str | None = None
    board_content: str | None = None
    tips: str | None = None
    summary: str | None = None
    pitfalls: str | None = None
    source: str | None = None
    figure_urls: list[str] = []
    # 结构化几何图形（JSXGraph），有才返回
    geometry: dict | None = None
    # 三维几何图形（Three.js），按原始 JSON 原样返回
    geometry3d: dict | None = None
    knowledge_points: list[KnowledgePointBrief] = []
    relations: list[RelatedQuestion] = []
    is_favorite: bool = False
    in_wrong_book: bool = False


class QuestionFilters(ORMModel):
    years: list[int]
    papers: list[str]
    regions: list[str]
    stages: list[str]
    origins: list[str]
    knowledge_points: list[KnowledgePointBrief]


class PapersGroup(ORMModel):
    year: int | None
    paper: str | None
    question_count: int
    total_score: float
    real_count: int


class HomeOverview(ORMModel):
    question_total: int
    real_total: int
    master_total: int
    variant_total: int
    kp_total: int
    paper_total: int
    year_span: list[int]
    countdown_days: int
    daily_question: QuestionBrief | None = None
    high_freq_points: list[dict] = []
    modules: list[dict] = []


class TopicSummary(ORMModel):
    id: int
    name: str
    parent_id: int | None
    parent_name: str | None
    module_name: str | None
    question_count: int
    difficulty_range: str | None
    exam_frequency: str | None


__all__ = [
    "TagOut",
    "KnowledgePointBrief",
    "QuestionBrief",
    "QuestionDetail",
    "RelatedQuestion",
    "QuestionFilters",
    "PapersGroup",
    "HomeOverview",
    "TopicSummary",
    "STAGES",
]
