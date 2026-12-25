from __future__ import annotations

from app.schemas.common import ORMModel


class KPNode(ORMModel):
    id: int
    name: str
    code: str | None = None
    parent_id: int | None = None
    level: int
    sort_order: int = 0
    exam_frequency: str | None = None
    literacy: str | None = None
    difficulty_range: str | None = None
    score_range: str | None = None
    exam_trend: str | None = None
    description: str | None = None
    question_count: int = 0
    children: list[KPNode] = []


class KPSummary(ORMModel):
    id: int
    name: str
    level: int
    parent_id: int | None = None
    parent_name: str | None = None
    module_name: str | None = None
    question_count: int = 0


KPNode.model_rebuild()
