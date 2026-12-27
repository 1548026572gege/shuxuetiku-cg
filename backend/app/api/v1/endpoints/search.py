"""检索后端诊断与索引重建（FTS5 默认，OpenSearch 可选）。"""

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_user_id
from app.core.config import settings
from app.db.base import get_db
from app.models.question import Question
from app.services import search_opensearch

router = APIRouter()


def _fts_stats(db: Session) -> tuple[bool, int]:
    """FTS5 虚表是否存在与其中题目条数；非 SQLite 或未建索引时返回 (False, 0)。"""
    try:
        exists = db.execute(
            text("SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = 'question_fts'")
        ).first()
        if exists is None:
            return False, 0
        count = db.execute(text("SELECT count(*) FROM question_fts")).scalar()
    except SQLAlchemyError:
        return False, 0
    return True, int(count or 0)


@router.get("/health", summary="检索后端健康状态")
def search_health(db: Session = Depends(get_db)) -> dict:
    fts_available, fts_doc_count = _fts_stats(db)
    return {
        "backend": settings.search_backend,
        "fts_available": fts_available,
        "fts_doc_count": fts_doc_count,
        "opensearch": search_opensearch.health(),
    }


@router.post("/reindex", summary="重建 OpenSearch 索引")
def reindex_opensearch(
    db: Session = Depends(get_db), user_id: int = Depends(require_user_id)
) -> dict:
    if not settings.opensearch_url:
        raise HTTPException(status_code=400, detail="未配置 OpenSearch")
    if not search_opensearch.available():
        raise HTTPException(status_code=503, detail="OpenSearch 服务不可用")
    if not search_opensearch.recreate_index():
        raise HTTPException(status_code=502, detail="OpenSearch 索引创建失败")

    questions = db.execute(
        select(Question).options(selectinload(Question.primary_kp), selectinload(Question.tags))
    ).scalars().all()
    rows = [search_opensearch.build_document(question) for question in questions]
    try:
        return search_opensearch.bulk_index(rows)
    except RuntimeError as exc:
        raise HTTPException(status_code=502, detail=f"写入失败：{exc}") from exc
