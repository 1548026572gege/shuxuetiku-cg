from fastapi import APIRouter, Depends
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.models.knowledge import KnowledgePoint
from app.schemas.question import TopicSummary
from app.services.knowledge import direct_question_counts

router = APIRouter()


@router.get("", response_model=list[TopicSummary], summary="题型专题列表")
def list_topics(
    module_id: int | None = None,
    level: int = 4,
    db: Session = Depends(get_db),
) -> list[TopicSummary]:
    nodes = db.execute(select(KnowledgePoint).order_by(KnowledgePoint.sort_order, KnowledgePoint.id)).scalars().all()
    by_id = {node.id: node for node in nodes}
    counts = direct_question_counts(db)

    def ancestors(node: KnowledgePoint) -> list[KnowledgePoint]:
        path: list[KnowledgePoint] = []
        current = by_id.get(node.parent_id) if node.parent_id else None
        while current is not None:
            path.append(current)
            current = by_id.get(current.parent_id) if current.parent_id else None
        return list(reversed(path))

    result: list[TopicSummary] = []
    for node in nodes:
        if node.level != level:
            continue
        path = ancestors(node)
        if module_id is not None and (not path or path[0].id != module_id):
            continue
        result.append(
            TopicSummary(
                id=node.id,
                name=node.name,
                parent_id=node.parent_id,
                parent_name=by_id[node.parent_id].name if node.parent_id in by_id else None,
                module_name=path[0].name if path else None,
                question_count=counts.get(node.id, 0),
                difficulty_range=node.difficulty_range,
                exam_frequency=node.exam_frequency,
            )
        )
    return result
