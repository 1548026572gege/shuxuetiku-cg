"""内容审核与版本留痕。"""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.content import ContentAudit, QuestionVersion
from app.models.question import Question

# 参与版本快照的字段：题干与解析类内容
SNAPSHOT_FIELDS = (
    "stem",
    "options",
    "answer",
    "analysis",
    "board_content",
    "tips",
    "pitfalls",
    "summary",
    "geometry",
    "question_type",
    "difficulty",
    "primary_kp_id",
)

ALLOWED_TARGETS = ("analysis", "board_content", "tips", "pitfalls", "summary")


def snapshot_question(question: Question) -> dict:
    return {field: getattr(question, field) for field in SNAPSHOT_FIELDS}


def add_version(db: Session, question: Question, editor_id: int | None, note: str | None) -> QuestionVersion:
    """按题目记录一版内容快照，版本号自增。"""
    last = db.execute(
        select(func.max(QuestionVersion.version_no)).where(
            QuestionVersion.question_id == question.id
        )
    ).scalar()
    version = QuestionVersion(
        question_id=question.id,
        version_no=(last or 0) + 1,
        snapshot=snapshot_question(question),
        change_note=note,
        editor_id=editor_id,
    )
    db.add(version)
    db.flush()
    return version


def restore_version(
    db: Session, question: Question, version: QuestionVersion, editor_id: int | None
) -> None:
    """回滚到指定版本；回滚前先把当前内容备份成新版本，避免丢改动。"""
    add_version(db, question, editor_id, f"回滚前自动备份（目标 v{version.version_no}）")
    for field, value in (version.snapshot or {}).items():
        if field in SNAPSHOT_FIELDS:
            setattr(question, field, value)
    db.flush()


def review_audit(
    db: Session,
    audit: ContentAudit,
    reviewer_id: int | None,
    approve: bool,
    note: str | None = None,
    apply: bool = True,
    target: str = "analysis",
) -> QuestionVersion | None:
    """审核待审内容；通过时可写入题目并生成版本快照。"""
    audit.status = "approved" if approve else "rejected"
    audit.reviewer_id = reviewer_id
    audit.review_note = note
    audit.reviewed_at = datetime.now()
    db.flush()

    if not (approve and apply):
        return None
    if target not in ALLOWED_TARGETS:
        target = "analysis"
    question = db.get(Question, audit.question_id)
    if question is None:
        return None
    setattr(question, target, audit.output)
    db.flush()
    return add_version(db, question, reviewer_id, f"审核通过写入 {target}（审核 #{audit.id}）")
