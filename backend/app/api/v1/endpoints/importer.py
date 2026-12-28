"""在线批量导入：把 LaTeX 文本解析成草稿批次，确认后写入题库。

流程：`POST /api/imports` 解析文本并建批次（题目只进 import_item 草稿，不入题库）→
`POST /api/imports/{id}/commit` 把待确认条目写入 `question`，题号冲突的跳过并记录原因。
不新增依赖：前端读文件内容后以 JSON 提交文本，因此不支持 zip 与 multipart。
"""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_teacher
from app.db.base import get_db
from app.models.importer import ImportBatch, ImportItem
from app.models.learning import User
from app.models.question import Question
from app.schemas.common import Message, Page
from app.schemas.importer import (
    ImportBatchDetailOut,
    ImportBatchOut,
    ImportCommitResult,
    ImportIn,
    ImportItemOut,
)
from app.services.tex_import import TexImportError, parse_tex

router = APIRouter()

# 单次导入的文本上限（2MB），与前端提示保持一致
MAX_CONTENT_BYTES = 2 * 1024 * 1024
# 新建批次时返回的预览条数
PREVIEW_LIMIT = 20
# 列表里的题干摘要字数
STEM_SUMMARY = 80


def _clip(text: str | None, limit: int) -> str | None:
    if not text:
        return None
    return text[:limit]


def _stem_summary(stem: str) -> str:
    text = re.sub(r"\s+", " ", stem or "").strip()
    return text[:STEM_SUMMARY] + ("…" if len(text) > STEM_SUMMARY else "")


def _find_duplicate(db: Session, code: str, stem: str, answer: str) -> Question | None:
    """题号相同，或题干与答案完全一致的题目视为重复，保证同一段文本重复导入幂等。"""
    return db.execute(
        select(Question)
        .where(
            (Question.code == code)
            | ((Question.stem == stem) & (Question.answer == answer))
        )
        .limit(1)
    ).scalars().first()


def _counts_map(db: Session, batch_ids: list[int]) -> dict[int, dict[str, int]]:
    """按批次分组统计条目状态，避免逐批查询。"""
    if not batch_ids:
        return {}
    rows = db.execute(
        select(ImportItem.batch_id, ImportItem.status, func.count(ImportItem.id))
        .where(ImportItem.batch_id.in_(batch_ids))
        .group_by(ImportItem.batch_id, ImportItem.status)
    ).all()
    result: dict[int, dict[str, int]] = {}
    for batch_id, status, count in rows:
        result.setdefault(batch_id, {})[status] = int(count)
    return result


def _batch_outs(db: Session, batches: list[ImportBatch]) -> list[ImportBatchOut]:
    counts = _counts_map(db, [batch.id for batch in batches])
    return [
        ImportBatchOut(
            id=batch.id,
            filename=batch.filename,
            status=batch.status,
            total=batch.total,
            parsed=batch.parsed,
            failed=batch.failed,
            imported=counts.get(batch.id, {}).get("imported", 0),
            skipped=counts.get(batch.id, {}).get("skipped", 0),
            created_at=batch.created_at,
        )
        for batch in batches
    ]


def _item_out(item: ImportItem) -> ImportItemOut:
    payload = item.payload or {}
    return ImportItemOut(
        id=item.id,
        code=payload.get("code"),
        stem=_stem_summary(str(payload.get("stem") or "")),
        question_type=int(payload.get("question_type") or 1),
        has_answer=bool(str(payload.get("answer") or "").strip()),
        has_analysis=bool(str(payload.get("analysis") or "").strip()),
        status=item.status,
        message=item.message,
        question_id=item.question_id,
    )


def _detail(
    db: Session, batch: ImportBatch, page: int, page_size: int
) -> ImportBatchDetailOut:
    base = _batch_outs(db, [batch])[0]
    item_total = db.scalar(
        select(func.count(ImportItem.id)).where(ImportItem.batch_id == batch.id)
    ) or 0
    items = db.execute(
        select(ImportItem)
        .where(ImportItem.batch_id == batch.id)
        .order_by(ImportItem.id)
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()
    return ImportBatchDetailOut(
        **base.model_dump(),
        items=[_item_out(item) for item in items],
        item_total=int(item_total),
        page=page,
        page_size=page_size,
    )


@router.post("/imports", response_model=ImportBatchDetailOut, summary="解析 LaTeX 文本并生成草稿批次")
def create_import(
    payload: ImportIn,
    db: Session = Depends(get_db),
    user: User = Depends(require_teacher),
) -> ImportBatchDetailOut:
    content = payload.content or ""
    if not content.strip():
        raise HTTPException(status_code=400, detail="文本内容不能为空")
    if len(content.encode("utf-8")) > MAX_CONTENT_BYTES:
        raise HTTPException(status_code=413, detail="文本超过 2MB 上限，请拆分后分批导入")

    filename = (payload.filename or "").strip()[:255] or "pasted.tex"
    try:
        drafts = parse_tex(content, filename)
    except TexImportError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    parsed = sum(1 for draft in drafts if not draft.error)
    batch = ImportBatch(
        filename=filename,
        created_by=user.id,
        status="draft",
        total=len(drafts),
        parsed=parsed,
        failed=len(drafts) - parsed,
    )
    db.add(batch)
    # 先取批次 id：题号缺失时用 IMPORT-{批次id}-{序号} 兜底
    db.flush()

    for index, draft in enumerate(drafts, start=1):
        if draft.error:
            db.add(
                ImportItem(
                    batch_id=batch.id,
                    payload=draft.as_payload(),
                    status="error",
                    message=_clip(draft.error, 255),
                )
            )
            continue
        if not draft.code:
            draft.code = f"IMPORT-{batch.id}-{index:02d}"
        # 重复导入同一段文本：题号或题干答案与题库一致时直接标记跳过，不再生成新题
        duplicate = _find_duplicate(
            db,
            draft.code,
            str(draft.stem or "").strip(),
            str(draft.answer or "").strip(),
        )
        if duplicate is not None:
            db.add(
                ImportItem(
                    batch_id=batch.id,
                    payload=draft.as_payload(),
                    status="skipped",
                    message="与题库已有题目重复，已跳过",
                )
            )
            continue
        db.add(
            ImportItem(
                batch_id=batch.id,
                payload=draft.as_payload(),
                status="pending",
                message=_clip(draft.note, 255),
            )
        )
    db.commit()
    db.refresh(batch)
    return _detail(db, batch, 1, PREVIEW_LIMIT)


@router.get("/imports", response_model=Page[ImportBatchOut], summary="我的导入批次（倒序）")
def list_imports(
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_teacher),
) -> Page[ImportBatchOut]:
    stmt = select(ImportBatch).where(ImportBatch.created_by == user.id)
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    batches = db.execute(
        stmt.order_by(ImportBatch.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()
    return Page[ImportBatchOut](
        items=_batch_outs(db, list(batches)), total=int(total), page=page, page_size=page_size
    )


@router.get(
    "/imports/{batch_id}", response_model=ImportBatchDetailOut, summary="导入批次详情与分页条目"
)
def get_import(
    batch_id: int,
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    db: Session = Depends(get_db),
    user: User = Depends(require_teacher),
) -> ImportBatchDetailOut:
    batch = db.get(ImportBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="导入批次不存在")
    return _detail(db, batch, page, page_size)


@router.post(
    "/imports/{batch_id}/commit", response_model=ImportCommitResult, summary="确认导入待处理条目"
)
def commit_import(
    batch_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_teacher),
) -> ImportCommitResult:
    batch = db.get(ImportBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="导入批次不存在")

    items = db.execute(
        select(ImportItem)
        .where(ImportItem.batch_id == batch.id, ImportItem.status == "pending")
        .order_by(ImportItem.id)
    ).scalars().all()

    imported = skipped = 0
    errors: list[str] = []
    for item in items:
        payload = item.payload or {}
        # 题号优先取源里的编号，缺失时按批次与条目兜底
        code = str(payload.get("code") or "").strip()[:64] or f"IMPORT-{batch.id}-{item.id:02d}"
        stem = str(payload.get("stem") or "").strip()
        answer = str(payload.get("answer") or "").strip()
        if not stem or not answer:
            item.status = "error"
            item.message = "题干或答案为空，无法入库"
            errors.append(f"{code}：题干或答案为空")
            continue
        if _find_duplicate(db, code, stem, answer) is not None:
            item.status = "skipped"
            item.message = "题号或题干答案与题库已有题目重复，已跳过"
            errors.append(f"{code}：与已有题目重复，已跳过")
            skipped += 1
            continue

        question = Question(
            code=code,
            origin="真题",
            stem=stem,
            options=payload.get("options") or None,
            answer=answer,
            analysis=payload.get("analysis") or None,
            question_type=int(payload.get("question_type") or 1),
            difficulty=int(payload.get("difficulty") or 2),
            year=payload.get("year"),
            paper=payload.get("paper"),
            region=payload.get("region"),
            source=payload.get("source") or None,
            score=payload.get("score"),
            status=2,
        )
        db.add(question)
        db.flush()
        item.status = "imported"
        item.question_id = question.id
        item.message = None
        imported += 1

    batch.status = "committed"
    db.commit()
    return ImportCommitResult(imported=imported, skipped=skipped, errors=errors[:20])


@router.delete("/imports/{batch_id}", response_model=Message, summary="删除导入批次（含草稿条目）")
def delete_import(
    batch_id: int,
    db: Session = Depends(get_db),
    user: User = Depends(require_teacher),
) -> Message:
    batch = db.get(ImportBatch, batch_id)
    if batch is None:
        raise HTTPException(status_code=404, detail="导入批次不存在")
    if batch.created_by is not None and batch.created_by != user.id:
        raise HTTPException(status_code=403, detail="只能删除自己创建的导入批次")
    db.delete(batch)
    db.commit()
    return Message(detail="已删除")
