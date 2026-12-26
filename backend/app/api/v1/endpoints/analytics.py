"""数据看板与运营指标接口。

三个接口均需登录，只读统计、不写库：概况（题库 / 使用 / 运营）、按日趋势与 Top 榜。
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import require_user_id
from app.db.base import get_db
from app.schemas.analytics import AnalyticsOverview, TopListsOut, TrendsOut
from app.services import analytics

router = APIRouter()


@router.get("/overview", response_model=AnalyticsOverview, summary="数据看板概况")
def analytics_overview(
    db: Session = Depends(get_db), _: int = Depends(require_user_id)
) -> AnalyticsOverview:
    return AnalyticsOverview(**analytics.overview(db))


@router.get("/trends", response_model=TrendsOut, summary="按日趋势")
def analytics_trends(
    days: int = Query(
        analytics.TREND_DAYS_DEFAULT,
        ge=analytics.TREND_DAYS_MIN,
        le=analytics.TREND_DAYS_MAX,
        description="自然日天数（含今日），7—90",
    ),
    db: Session = Depends(get_db),
    _: int = Depends(require_user_id),
) -> TrendsOut:
    return TrendsOut(**analytics.trends(db, days))


@router.get("/top", response_model=TopListsOut, summary="Top 榜")
def analytics_top(
    limit: int = Query(
        analytics.TOP_LIMIT_DEFAULT,
        ge=analytics.TOP_LIMIT_MIN,
        le=analytics.TOP_LIMIT_MAX,
        description="每张榜的条数，1—30",
    ),
    db: Session = Depends(get_db),
    _: int = Depends(require_user_id),
) -> TopListsOut:
    return TopListsOut(**analytics.top_lists(db, limit))
