"""内容审核与题目版本接口。"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import optional_user_id, require_user_id
from app.db.base import get_db
from app.models.content import ContentAudit, QuestionVersion
from app.models.learning import User
from app.models.question import Question
from app.schemas.audit import (
    AuditCreate,
    AuditOut,
    AuditQueueItem,
    AuditQueuePage,
    AuditReview,
    VersionCreate,
    VersionOut,
)
from app.services.audit import add_version, restore_version, review_audit

router = APIRouter()

# 工作台列表里的题干与待审正文只做摘要展示，避免一次返回大段解析
STEM_LIMIT = 120
OUTPUT_LIMIT = 300


def _clip(text: str | None, limit: int) -> str:
    """压缩空白后按字数截断，超出部分用省略号代替。"""
    value = " ".join((text or "").split())
    return value if len(value) <= limit else f"{value[:limit]}…"


def _ensure_question(db: Session, question_id: int) -> Question:
    question = db.get(Question, question_id)
    if question is None:
        raise HTTPException(status_code=404, detail="题目不存在")
    return question


def _user_name(db: Session, user_id: int | None) -> str | None:
    if user_id is None:
        return None
    user = db.get(User, user_id)
    return user.nickname or user.username if user else None


def _audit_out(db: Session, audit: ContentAudit) -> AuditOut:
    data = AuditOut.model_validate(audit)
    data.reviewer_name = _user_name(db, audit.reviewer_id)
    return data


def _version_out(db: Session, version: QuestionVersion) -> VersionOut:
    data = VersionOut.model_validate(version)
    data.editor_name = _user_name(db, version.editor_id)
    return data


@router.get("/audits", response_model=AuditQueuePage, summary="全局待审内容队列")
def list_audit_queue(
    status: str = Query("pending", pattern="^(pending|approved|rejected|all)$"),
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    _: int = Depends(require_user_id),
) -> AuditQueuePage:
    stmt = select(ContentAudit, Question).join(Question, ContentAudit.question_id == Question.id)
    if status != "all":
        stmt = stmt.where(ContentAudit.status == status)
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(
        stmt.order_by(ContentAudit.id.desc()).offset((page - 1) * page_size).limit(page_size)
    ).all()

    items = [
        AuditQueueItem(
            id=audit.id,
            question_id=question.id,
            question_code=question.code,
            stem=_clip(question.stem, STEM_LIMIT),
            source=audit.source,
            model=audit.model,
            output=_clip(audit.output, OUTPUT_LIMIT),
            created_at=audit.created_at,
            reviewer_name=_user_name(db, audit.reviewer_id),
        )
        for audit, question in rows
    ]
    return AuditQueuePage(items=items, total=total, page=page, page_size=page_size)


@router.get("/questions/{question_id}/audits", response_model=list[AuditOut], summary="审核记录")
def list_audits(
    question_id: int,
    status: str | None = Query(None, pattern="^(pending|approved|rejected)$"),
    db: Session = Depends(get_db),
) -> list[AuditOut]:
    _ensure_question(db, question_id)
    stmt = select(ContentAudit).where(ContentAudit.question_id == question_id)
    if status:
        stmt = stmt.where(ContentAudit.status == status)
    rows = db.execute(stmt.order_by(ContentAudit.id.desc())).scalars().all()
    return [_audit_out(db, row) for row in rows]


@router.post(
    "/questions/{question_id}/audits",
    response_model=AuditOut,
    status_code=201,
    summary="提交待审内容",
)
def create_audit(
    question_id: int,
    payload: AuditCreate,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> AuditOut:
    _ensure_question(db, question_id)
    audit = ContentAudit(
        question_id=question_id,
        source=payload.source,
        model=payload.model,
        prompt_hash=payload.prompt_hash,
        output=payload.output,
        status="pending",
    )
    db.add(audit)
    db.commit()
    db.refresh(audit)
    return _audit_out(db, audit)


@router.post("/audits/{audit_id}/review", response_model=AuditOut, summary="审核通过或驳回")
def review(
    audit_id: int,
    payload: AuditReview,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> AuditOut:
    audit = db.get(ContentAudit, audit_id)
    if audit is None:
        raise HTTPException(status_code=404, detail="审核记录不存在")
    if audit.status != "pending":
        raise HTTPException(status_code=409, detail="该内容已审核，不能重复处理")
    review_audit(
        db,
        audit,
        reviewer_id=user_id,
        approve=payload.approve,
        note=payload.note,
        apply=payload.apply,
        target=payload.target,
    )
    db.commit()
    db.refresh(audit)
    return _audit_out(db, audit)


@router.get("/questions/{question_id}/versions", response_model=list[VersionOut], summary="内容版本列表")
def list_versions(
    question_id: int,
    db: Session = Depends(get_db),
    _: int | None = Depends(optional_user_id),
) -> list[VersionOut]:
    _ensure_question(db, question_id)
    rows = db.execute(
        select(QuestionVersion)
        .where(QuestionVersion.question_id == question_id)
        .order_by(QuestionVersion.version_no.desc())
    ).scalars().all()
    return [_version_out(db, row) for row in rows]


@router.post(
    "/questions/{question_id}/versions",
    response_model=VersionOut,
    status_code=201,
    summary="保存当前内容为新版本",
)
def create_version(
    question_id: int,
    payload: VersionCreate,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> VersionOut:
    question = _ensure_question(db, question_id)
    version = add_version(db, question, user_id, payload.note or "手动保存版本")
    db.commit()
    db.refresh(version)
    return _version_out(db, version)


@router.post("/versions/{version_id}/restore", response_model=VersionOut, summary="回滚到指定版本")
def restore(
    version_id: int,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> VersionOut:
    version = db.get(QuestionVersion, version_id)
    if version is None:
        raise HTTPException(status_code=404, detail="版本不存在")
    question = _ensure_question(db, version.question_id)
    restore_version(db, question, version, user_id)
    # 回滚后再记一版，形成“回滚前/回滚后”双记录
    latest = add_version(db, question, user_id, f"回滚到 v{version.version_no}")
    db.commit()
    db.refresh(latest)
    return _version_out(db, latest)
