"""知识追踪：考点掌握概率、单考点掌握曲线与按历史作答重建。"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.deps import require_user_id
from app.db.base import get_db
from app.models.knowledge import KnowledgePoint
from app.schemas.tracing import (
    CurveOut,
    CurvePoint,
    TracingModuleItem,
    TracingStateItem,
    TracingStateOut,
)
from app.services.tracing import bootstrap, curve, module_summary, state_list

router = APIRouter()


@router.get("/state", response_model=TracingStateOut, summary="考点掌握概率")
def tracing_state(
    module_id: int | None = None,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> TracingStateOut:
    items = state_list(db, user_id, module_id=module_id)
    return TracingStateOut(
        items=[TracingStateItem(**item) for item in items],
        modules=[TracingModuleItem(**item) for item in module_summary(items)],
    )


@router.get("/curve/{kp_id}", response_model=CurveOut, summary="单考点掌握曲线")
def tracing_curve(
    kp_id: int,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> CurveOut:
    node = db.get(KnowledgePoint, kp_id)
    # 追踪只落在第三级考点上，模块/章节/题型节点没有可回放的序列
    if node is None or node.level != 3:
        raise HTTPException(status_code=400, detail="仅支持第三级考点")
    data = curve(db, user_id, kp_id)
    return CurveOut(
        points=[CurvePoint(**point) for point in data["points"]],
        current=data["current"],
        attempts=data["attempts"],
        correct=data["correct"],
    )


@router.post("/rebuild", summary="重建知识追踪数据")
def rebuild_tracing(
    db: Session = Depends(get_db), user_id: int = Depends(require_user_id)
) -> dict:
    counts = bootstrap(db, user_id)
    db.commit()
    return counts
