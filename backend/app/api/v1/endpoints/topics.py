from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.models.knowledge import KnowledgePoint
from app.schemas.question import TopicSummary
from app.services.knowledge import build_knowledge_tree

router = APIRouter()


@router.get("", response_model=list[TopicSummary], summary="题型专题列表")
def list_topics(
    module_id: int | None = None,
    level: int = 4,
    db: Session = Depends(get_db),
) -> list[TopicSummary]:
    # 题型本身通常不直接挂题，题量取「自身 + 后代」的汇总值
    roots = build_knowledge_tree(db)
    result: list[TopicSummary] = []

    def walk(
        node: dict, root_id: int, root_name: str, parent_name: str | None, parent_count: int
    ) -> None:
        if node["level"] == level and (module_id is None or module_id == root_id):
            # 题型本身不直接挂题，题量沿用所属考点的汇总值
            count = node["question_count"] or parent_count
            result.append(
                TopicSummary(
                    id=node["id"],
                    name=node["name"],
                    parent_id=node["parent_id"],
                    parent_name=parent_name,
                    module_name=root_name,
                    question_count=count,
                    difficulty_range=node["difficulty_range"],
                    exam_frequency=node["exam_frequency"],
                )
            )
        for child in node["children"]:
            walk(child, root_id, root_name, node["name"], node["question_count"])

    for root in roots:
        walk(root, root["id"], root["name"], None, root["question_count"])

    return result
