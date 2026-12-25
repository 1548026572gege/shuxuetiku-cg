from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.base import get_db
from app.models.knowledge import KnowledgePoint
from app.schemas.knowledge import KPNode, KPSummary
from app.services.knowledge import build_knowledge_tree, find_node_path
from app.services.knowledge import direct_question_counts

router = APIRouter()


@router.get("/tree", response_model=list[KPNode], summary="知识体系四级树")
def knowledge_tree(db: Session = Depends(get_db)) -> list[KPNode]:
    return [KPNode.model_validate(node) for node in build_knowledge_tree(db)]


@router.get("/{kp_id}", response_model=KPSummary, summary="考点详情")
def knowledge_detail(kp_id: int, db: Session = Depends(get_db)) -> KPSummary:
    node = db.get(KnowledgePoint, kp_id)
    if node is None:
        raise HTTPException(status_code=404, detail="考点不存在")
    path = find_node_path(db, kp_id)
    module_name = path[0].name if path else None
    parent_name = path[-2].name if len(path) >= 2 else None
    counts = direct_question_counts(db)
    return KPSummary(
        id=node.id,
        name=node.name,
        level=node.level,
        parent_id=node.parent_id,
        parent_name=parent_name,
        module_name=module_name,
        question_count=counts.get(node.id, 0),
    )
