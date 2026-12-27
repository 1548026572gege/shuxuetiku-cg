"""校本题库：建校、邀请码加入、从主库导入校本题与成员查看。

隔离口径：公共题（`question.school_id` 为空）+ 自己加入/创建的学校下的题才可见，
未登录只能看公共题。校本题从公共题复制而来，题号加 `-S{学校 id}` 后缀避免与主库冲突；
已复制过的题重复导入时跳过并在结果里给出原因。
"""

from __future__ import annotations

import secrets

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import require_user_id
from app.core.constants import DIFFICULTY_LABELS, QUESTION_TYPES, label
from app.db.base import get_db
from app.models.learning import User
from app.models.question import Question, QuestionFigure
from app.models.school import School, SchoolMember
from app.schemas.school import (
    JoinIn,
    SchoolCreateIn,
    SchoolDetailOut,
    SchoolDifficultyBucket,
    SchoolImportIn,
    SchoolImportOut,
    SchoolImportRecord,
    SchoolImportSkipped,
    SchoolMemberOut,
    SchoolOut,
    SchoolQuestionPage,
    SchoolTypeBucket,
)

router = APIRouter()

# 邀请码字符集：与班级作业一致，去掉 0/O/1/I 等易混字符
INVITE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
INVITE_LENGTH = 8
STEM_DIGEST_LEN = 120
RECENT_IMPORT_LIMIT = 5


def _new_invite_code(db: Session) -> str:
    """生成 8 位邀请码：与库中已有码碰撞时循环重试。"""
    while True:
        code = "".join(secrets.choice(INVITE_ALPHABET) for _ in range(INVITE_LENGTH))
        exists = db.execute(select(School.id).where(School.invite_code == code)).first()
        if exists is None:
            return code


def _user_name(user: User | None) -> str:
    if user is None:
        return "已注销用户"
    return user.nickname or user.username


def _digest(text: str, limit: int = STEM_DIGEST_LEN) -> str:
    """把题干压成单行摘要，超长截断。"""
    flat = " ".join((text or "").split())
    return flat if len(flat) <= limit else f"{flat[:limit]}…"


def _member_role(db: Session, school_id: int, user_id: int) -> str | None:
    return db.execute(
        select(SchoolMember.role).where(
            SchoolMember.school_id == school_id, SchoolMember.user_id == user_id
        )
    ).scalar_one_or_none()


def _require_member(db: Session, school_id: int, user_id: int) -> str:
    """非本校成员一律 403（校本题库仅对成员可见）。"""
    role = _member_role(db, school_id, user_id)
    if role is None:
        raise HTTPException(status_code=403, detail="你不是该校成员")
    return role


def _require_owner(db: Session, school_id: int, user_id: int) -> str:
    """导入与删除只允许学校创建者操作。"""
    role = _require_member(db, school_id, user_id)
    if role != "owner":
        raise HTTPException(status_code=403, detail="只有学校创建者可以管理校本题")
    return role


def visible_school_ids(db: Session, user_id: int | None) -> list[int]:
    """当前用户可见的学校 id：我创建的与我加入的（成员表已含创建者）。"""
    if user_id is None:
        return []
    return list(
        db.execute(
            select(SchoolMember.school_id).where(SchoolMember.user_id == user_id)
        ).scalars()
    )


def _school_outs(db: Session, rows: list[tuple[School, str]]) -> list[SchoolOut]:
    """批量组装学校摘要：成员数与校本题数按学校分组统计一次。"""
    if not rows:
        return []
    school_ids = [school.id for school, _ in rows]
    member_counts = dict(
        db.execute(
            select(SchoolMember.school_id, func.count(SchoolMember.id))
            .where(SchoolMember.school_id.in_(school_ids))
            .group_by(SchoolMember.school_id)
        ).all()
    )
    question_counts = dict(
        db.execute(
            select(Question.school_id, func.count(Question.id))
            .where(Question.school_id.in_(school_ids))
            .group_by(Question.school_id)
        ).all()
    )
    owner_ids = {school.owner_id for school, _ in rows if school.owner_id is not None}
    owners = (
        {user.id: user for user in db.execute(select(User).where(User.id.in_(owner_ids))).scalars()}
        if owner_ids
        else {}
    )

    result: list[SchoolOut] = []
    for school, role in rows:
        result.append(
            SchoolOut(
                id=school.id,
                name=school.name,
                role=role,
                owner_name=_user_name(owners.get(school.owner_id)) if school.owner_id else None,
                member_count=int(member_counts.get(school.id, 0)),
                question_count=int(question_counts.get(school.id, 0)),
                # 邀请码对全体成员可见，便于成员转给同校同事
                invite_code=school.invite_code,
                created_at=school.created_at,
            )
        )
    return result


def _school_out(db: Session, school: School, role: str) -> SchoolOut:
    return _school_outs(db, [(school, role)])[0]


def _copy_to_school(db: Session, source: Question, school_id: int, code: str) -> Question:
    """把公共题复制成校本题：正文与考点标签一并复制，配图复用原文件路径，不复制关联题。"""
    copied = Question(
        code=code,
        origin=source.origin,
        stem=source.stem,
        options=source.options,
        geometry=source.geometry,
        geometry3d=source.geometry3d,
        answer=source.answer,
        analysis=source.analysis,
        board_content=source.board_content,
        tips=source.tips,
        summary=source.summary,
        pitfalls=source.pitfalls,
        question_type=source.question_type,
        difficulty=source.difficulty,
        year=source.year,
        paper=source.paper,
        region=source.region,
        source=source.source,
        stage=source.stage,
        score=source.score,
        duration=source.duration,
        status=source.status,
        primary_kp_id=source.primary_kp_id,
        school_id=school_id,
        knowledge_points=list(source.knowledge_points),
        tags=list(source.tags),
    )
    db.add(copied)
    db.flush()

    # 配图按原顺序复制记录，url 直接复用原文件（不重复落盘）
    figures = db.execute(
        select(QuestionFigure)
        .where(QuestionFigure.question_id == source.id)
        .order_by(QuestionFigure.sort_order, QuestionFigure.id)
    ).scalars().all()
    for figure in figures:
        db.add(
            QuestionFigure(
                question_id=copied.id,
                sort_order=figure.sort_order,
                url=figure.url,
                source_path=figure.source_path,
            )
        )
    return copied


@router.post("/schools", response_model=SchoolOut, summary="创建学校（校本题库）")
def create_school(
    payload: SchoolCreateIn,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> SchoolOut:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="学校名称不能为空")

    school = School(name=name, invite_code=_new_invite_code(db), owner_id=user_id)
    db.add(school)
    db.flush()
    # 创建者自动成为学校管理员
    db.add(SchoolMember(school_id=school.id, user_id=user_id, role="owner"))
    db.commit()
    db.refresh(school)
    return _school_out(db, school, "owner")


@router.get("/schools", response_model=list[SchoolOut], summary="我创建或加入的学校")
def list_schools(
    db: Session = Depends(get_db), user_id: int = Depends(require_user_id)
) -> list[SchoolOut]:
    rows = db.execute(
        select(School, SchoolMember.role)
        .join(SchoolMember, SchoolMember.school_id == School.id)
        .where(SchoolMember.user_id == user_id)
        .order_by(School.id.desc())
    ).all()
    return _school_outs(db, [(school, role) for school, role in rows])


@router.post("/schools/join", response_model=SchoolOut, summary="凭邀请码加入学校")
def join_school(
    payload: JoinIn,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> SchoolOut:
    code = payload.invite_code.strip().upper()
    school = None
    if code:
        school = db.execute(select(School).where(School.invite_code == code)).scalars().first()
    if school is None:
        raise HTTPException(status_code=404, detail="邀请码不存在")
    if _member_role(db, school.id, user_id) is not None:
        raise HTTPException(status_code=409, detail="你已经加入该学校")

    db.add(SchoolMember(school_id=school.id, user_id=user_id, role="member"))
    db.commit()
    db.refresh(school)
    return _school_out(db, school, "member")


@router.get(
    "/schools/{school_id}", response_model=SchoolDetailOut, summary="学校详情（成员与题目统计）"
)
def get_school_detail(
    school_id: int,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> SchoolDetailOut:
    school = db.get(School, school_id)
    if school is None:
        raise HTTPException(status_code=404, detail="学校不存在")
    role = _require_member(db, school_id, user_id)

    members = db.execute(
        select(SchoolMember, User)
        .join(User, SchoolMember.user_id == User.id)
        .where(SchoolMember.school_id == school_id)
        .order_by(SchoolMember.id)
    ).all()
    member_items = [
        SchoolMemberOut(
            user_id=user.id, name=_user_name(user), role=member.role, joined_at=member.joined_at
        )
        for member, user in members
    ]

    type_dist = [
        SchoolTypeBucket(
            question_type=question_type,
            label=label(QUESTION_TYPES, question_type),
            count=int(count),
        )
        for question_type, count in db.execute(
            select(Question.question_type, func.count(Question.id))
            .where(Question.school_id == school_id)
            .group_by(Question.question_type)
            .order_by(Question.question_type)
        ).all()
    ]
    difficulty_dist = [
        SchoolDifficultyBucket(
            difficulty=difficulty,
            label=label(DIFFICULTY_LABELS, difficulty),
            count=int(count),
        )
        for difficulty, count in db.execute(
            select(Question.difficulty, func.count(Question.id))
            .where(Question.school_id == school_id)
            .group_by(Question.difficulty)
            .order_by(Question.difficulty)
        ).all()
    ]
    recent = db.execute(
        select(Question)
        .where(Question.school_id == school_id)
        .order_by(Question.created_at.desc(), Question.id.desc())
        .limit(RECENT_IMPORT_LIMIT)
    ).scalars().all()
    recent_imports = [
        SchoolImportRecord(
            question_id=question.id,
            code=question.code,
            stem=_digest(question.stem),
            created_at=question.created_at,
        )
        for question in recent
    ]

    base = _school_out(db, school, role)
    return SchoolDetailOut(
        **base.model_dump(),
        members=member_items,
        type_dist=type_dist,
        difficulty_dist=difficulty_dist,
        recent_imports=recent_imports,
    )


@router.post(
    "/schools/{school_id}/import", response_model=SchoolImportOut, summary="从主库导入校本题"
)
def import_from_public(
    school_id: int,
    payload: SchoolImportIn,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> SchoolImportOut:
    school = db.get(School, school_id)
    if school is None:
        raise HTTPException(status_code=404, detail="学校不存在")
    _require_owner(db, school_id, user_id)

    # 同一次提交里重复的题号只处理一次，保持入参顺序
    ordered_ids = list(dict.fromkeys(payload.question_ids))
    imported_ids: list[int] = []
    skipped: list[SchoolImportSkipped] = []
    for question_id in ordered_ids:
        source = db.execute(
            select(Question)
            .where(Question.id == question_id)
            .options(selectinload(Question.knowledge_points), selectinload(Question.tags))
        ).scalars().first()
        if source is None:
            skipped.append(SchoolImportSkipped(question_id=question_id, reason="题目不存在"))
            continue
        if source.school_id is not None:
            if source.school_id == school_id:
                skipped.append(SchoolImportSkipped(question_id=question_id, reason="已是本校题目"))
                continue
            raise HTTPException(
                status_code=400, detail=f"题目 {source.code} 属于其他学校，不能导入"
            )
        code = f"{source.code}-S{school_id}"
        if db.execute(select(Question.id).where(Question.code == code)).first() is not None:
            skipped.append(SchoolImportSkipped(question_id=question_id, reason="本校已有该题"))
            continue
        imported_ids.append(_copy_to_school(db, source, school_id, code).id)

    db.commit()
    return SchoolImportOut(
        imported=len(imported_ids),
        skipped=len(skipped),
        ids=imported_ids,
        skipped_reasons=skipped,
    )


@router.delete(
    "/schools/{school_id}/questions/{question_id}",
    status_code=204,
    summary="删除本校题目",
)
def delete_school_question(
    school_id: int,
    question_id: int,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> Response:
    school = db.get(School, school_id)
    if school is None:
        raise HTTPException(status_code=404, detail="学校不存在")
    _require_owner(db, school_id, user_id)

    question = db.get(Question, question_id)
    if question is None or question.school_id != school_id:
        raise HTTPException(status_code=400, detail="只能删除本校的题目")

    # 配图记录显式删除（SQLite 默认不启用外键级联），考点与标签关联交给 ORM 关系清空
    db.execute(delete(QuestionFigure).where(QuestionFigure.question_id == question_id))
    question.knowledge_points = []
    question.tags = []
    db.delete(question)
    db.commit()
    return Response(status_code=204)


@router.get(
    "/schools/{school_id}/questions",
    response_model=SchoolQuestionPage,
    summary="本校题目列表",
)
def list_school_questions(
    school_id: int,
    question_type: int | None = None,
    difficulty: int | None = None,
    page: int = Query(1, ge=1),
    page_size: int = Query(10, ge=1, le=100),
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> SchoolQuestionPage:
    school = db.get(School, school_id)
    if school is None:
        raise HTTPException(status_code=404, detail="学校不存在")
    _require_member(db, school_id, user_id)

    conditions = [Question.school_id == school_id]
    if question_type is not None:
        conditions.append(Question.question_type == question_type)
    if difficulty is not None:
        conditions.append(Question.difficulty == difficulty)
    total = db.execute(
        select(func.count()).select_from(Question).where(*conditions)
    ).scalar_one()
    items = db.execute(
        select(Question)
        .where(*conditions)
        .options(selectinload(Question.primary_kp), selectinload(Question.tags))
        .order_by(Question.created_at.desc(), Question.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).scalars().all()
    return SchoolQuestionPage(items=list(items), total=total, page=page, page_size=page_size)
