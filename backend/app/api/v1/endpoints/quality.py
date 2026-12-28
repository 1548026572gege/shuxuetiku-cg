"""题目质量看板与难度校准接口。

四个接口均需教师/管理员账号：概况、异常清单、难度建议、按实测校准难度（默认 dry_run 只预览）。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_teacher
from app.db.base import get_db
from app.models.learning import User
from app.schemas.quality import (
    CalibrateIn,
    CalibrateOut,
    DifficultySuggestionOut,
    IssuePage,
    OverviewOut,
)
from app.services import quality

router = APIRouter()


@router.get("/overview", response_model=OverviewOut, summary="题库质量概况")
def quality_overview(
    db: Session = Depends(get_db), _: User = Depends(require_teacher)
) -> OverviewOut:
    return OverviewOut(**quality.overview(db))


@router.get("/issues", response_model=IssuePage, summary="异常清单")
def quality_issues(
    kind: str = Query(..., pattern=quality.issue_kind_pattern(), description="异常类型"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: User = Depends(require_teacher),
) -> IssuePage:
    return IssuePage(**quality.issue_list(db, kind, page=page, page_size=page_size))


@router.get(
    "/difficulty-suggestions",
    response_model=list[DifficultySuggestionOut],
    summary="难度校准建议",
)
def quality_difficulty_suggestions(
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db),
    _: User = Depends(require_teacher),
) -> list[DifficultySuggestionOut]:
    rows = quality.difficulty_suggestions(db, limit=limit)
    return [DifficultySuggestionOut(**row) for row in rows]


@router.post("/calibrate", response_model=CalibrateOut, summary="按实测正确率校准难度")
def quality_calibrate(
    payload: CalibrateIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_teacher),
) -> CalibrateOut:
    result = quality.calibrate(
        db, payload.question_ids, dry_run=payload.dry_run, editor_id=user.id
    )
    if not payload.dry_run:
        db.commit()
    return CalibrateOut(**result)
