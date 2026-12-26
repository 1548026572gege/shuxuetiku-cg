"""班级作业：建班、邀请码加入、按试卷布置作业、完成标记与提交名单。

演示环境不区分角色：任何登录用户都能建班、布置作业、加入别人的班；
班级创建者视为该班的「老师」，其余成员视为「学生」。
"""

from __future__ import annotations

import secrets
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import require_user_id
from app.db.base import get_db
from app.models.classroom import Assignment, AssignmentSubmission, ClassGroup, ClassMember
from app.models.learning import PaperRecord, User, UserAnswer
from app.models.paper import Paper
from app.models.question import Question
from app.schemas.classroom import (
    AssignmentCreateIn,
    AssignmentDetailOut,
    AssignmentOut,
    ClassCreateIn,
    ClassDetailOut,
    ClassMemberOut,
    ClassOut,
    JoinIn,
    PendingMemberOut,
    SubmissionIn,
    SubmissionOut,
)

router = APIRouter()

# 邀请码字符集：去掉 0/O/1/I 等易混字符，便于口头或手写传递
INVITE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
INVITE_LENGTH = 8
# 真题卷作业的题量与分值口径与整卷模拟一致：客观题每题 5 分，解答题不计自动分
OBJECTIVE_TYPES = (1, 2, 3)
SOLVE_TYPES = (4, 5, 6)
OBJECTIVE_SCORE = 5.0


def _new_invite_code(db: Session) -> str:
    """生成 8 位邀请码：与库中已有码碰撞时循环重试。"""
    while True:
        code = "".join(secrets.choice(INVITE_ALPHABET) for _ in range(INVITE_LENGTH))
        exists = db.execute(select(ClassGroup.id).where(ClassGroup.invite_code == code)).first()
        if exists is None:
            return code


def _user_name(user: User | None) -> str:
    if user is None:
        return "已注销用户"
    return user.nickname or user.username


def _member_role(db: Session, class_id: int, user_id: int) -> str | None:
    return db.execute(
        select(ClassMember.role).where(
            ClassMember.class_id == class_id, ClassMember.user_id == user_id
        )
    ).scalar_one_or_none()


def _require_member(db: Session, class_id: int, user_id: int) -> str:
    """非本班成员一律 403（班级仅对成员可见）。"""
    role = _member_role(db, class_id, user_id)
    if role is None:
        raise HTTPException(status_code=403, detail="你不是该班级成员")
    return role


def _class_outs(db: Session, rows: list[tuple[ClassGroup, str]]) -> list[ClassOut]:
    """批量组装班级摘要：成员数、作业数按班级分组统计一次。"""
    if not rows:
        return []
    class_ids = [group.id for group, _ in rows]
    member_counts = dict(
        db.execute(
            select(ClassMember.class_id, func.count(ClassMember.id))
            .where(ClassMember.class_id.in_(class_ids))
            .group_by(ClassMember.class_id)
        ).all()
    )
    assignment_counts = dict(
        db.execute(
            select(Assignment.class_id, func.count(Assignment.id))
            .where(Assignment.class_id.in_(class_ids))
            .group_by(Assignment.class_id)
        ).all()
    )
    owner_ids = {group.owner_id for group, _ in rows if group.owner_id is not None}
    owners = (
        {user.id: user for user in db.execute(select(User).where(User.id.in_(owner_ids))).scalars()}
        if owner_ids
        else {}
    )

    result: list[ClassOut] = []
    for group, role in rows:
        result.append(
            ClassOut(
                id=group.id,
                name=group.name,
                description=group.description,
                role=role,
                owner_name=_user_name(owners.get(group.owner_id)) if group.owner_id else None,
                member_count=int(member_counts.get(group.id, 0)),
                assignment_count=int(assignment_counts.get(group.id, 0)),
                # 邀请码只回显给班级创建者
                invite_code=group.invite_code if role == "owner" else None,
                created_at=group.created_at,
            )
        )
    return result


def _class_out(db: Session, group: ClassGroup, role: str) -> ClassOut:
    return _class_outs(db, [(group, role)])[0]


def _real_paper_stats(db: Session, keys: set[tuple[int, str]]) -> dict[tuple[int, str], tuple[int, float]]:
    """真题卷作业的题量与总分：按题库中同年级同卷别的题目统计（客观题每题 5 分）。"""
    stats: dict[tuple[int, str], tuple[int, float]] = {}
    for year, paper in keys:
        rows = db.execute(
            select(Question.question_type, func.count(Question.id))
            .where(Question.year == year, Question.paper == paper)
            .group_by(Question.question_type)
        ).all()
        total_count = sum(int(count) for _, count in rows)
        objective_count = sum(int(count) for question_type, count in rows if question_type in OBJECTIVE_TYPES)
        stats[(year, paper)] = (total_count, objective_count * OBJECTIVE_SCORE)
    return stats


def _pending_grading_counts(
    db: Session, assignments: list[Assignment], member_ids: dict[int, list[int]]
) -> dict[tuple[int, int, str], int]:
    """按班级统计真题卷作业的待批改解答题数（本班成员整卷作答且尚未批改）。"""
    result: dict[tuple[int, int, str], int] = {}
    for assignment in assignments:
        if assignment.kind != "real" or not assignment.real_year or not assignment.real_paper:
            continue
        key = (assignment.class_id, assignment.real_year, assignment.real_paper)
        if key in result:
            continue
        user_ids = member_ids.get(assignment.class_id) or []
        if not user_ids:
            result[key] = 0
            continue
        result[key] = db.execute(
            select(func.count())
            .select_from(UserAnswer)
            .join(Question, UserAnswer.question_id == Question.id)
            .join(PaperRecord, UserAnswer.paper_record_id == PaperRecord.id)
            .where(
                UserAnswer.user_id.in_(user_ids),
                UserAnswer.mode == "exam",
                UserAnswer.reviewed_at.is_(None),
                Question.question_type.in_(SOLVE_TYPES),
                PaperRecord.year == assignment.real_year,
                PaperRecord.paper == assignment.real_paper,
            )
        ).scalar_one()
    return result


def _assignment_outs(
    db: Session, assignments: list[Assignment], user_id: int
) -> list[AssignmentOut]:
    """批量组装作业：试卷题量/总分、已完成人数、班级人数与我的完成状态。"""
    if not assignments:
        return []
    assignment_ids = [assignment.id for assignment in assignments]
    paper_ids = {assignment.paper_id for assignment in assignments if assignment.paper_id is not None}
    class_ids = {assignment.class_id for assignment in assignments}

    papers = {
        paper.id: paper for paper in db.execute(select(Paper).where(Paper.id.in_(paper_ids))).scalars()
    } if paper_ids else {}
    groups = {
        group.id: group
        for group in db.execute(select(ClassGroup).where(ClassGroup.id.in_(class_ids))).scalars()
    }
    member_rows = db.execute(
        select(ClassMember.class_id, ClassMember.user_id).where(ClassMember.class_id.in_(class_ids))
    ).all()
    member_ids: dict[int, list[int]] = {}
    for class_id, member_user_id in member_rows:
        member_ids.setdefault(class_id, []).append(member_user_id)
    member_counts = {class_id: len(ids) for class_id, ids in member_ids.items()}
    done_counts = dict(
        db.execute(
            select(AssignmentSubmission.assignment_id, func.count(AssignmentSubmission.id))
            .where(AssignmentSubmission.assignment_id.in_(assignment_ids))
            .group_by(AssignmentSubmission.assignment_id)
        ).all()
    )
    mine = {
        submission.assignment_id: submission
        for submission in db.execute(
            select(AssignmentSubmission).where(
                AssignmentSubmission.assignment_id.in_(assignment_ids),
                AssignmentSubmission.user_id == user_id,
            )
        ).scalars()
    }
    real_stats = _real_paper_stats(
        db,
        {
            (assignment.real_year, assignment.real_paper)
            for assignment in assignments
            if assignment.kind == "real" and assignment.real_year and assignment.real_paper
        },
    )
    pending_grading = _pending_grading_counts(db, assignments, member_ids)

    result: list[AssignmentOut] = []
    for assignment in assignments:
        paper = papers.get(assignment.paper_id) if assignment.paper_id is not None else None
        group = groups.get(assignment.class_id)
        submission = mine.get(assignment.id)
        is_real = assignment.kind == "real" and assignment.real_year is not None and bool(assignment.real_paper)
        real_count, real_score = (
            real_stats.get((assignment.real_year, assignment.real_paper)) if is_real else (0, 0.0)
        )
        if is_real:
            paper_title = f"{assignment.real_year}-{assignment.real_paper}"
        else:
            paper_title = paper.title if paper is not None else "试卷已删除"
        result.append(
            AssignmentOut(
                id=assignment.id,
                class_id=assignment.class_id,
                class_name=group.name if group is not None else "未知班级",
                paper_id=assignment.paper_id,
                paper_title=paper_title,
                title=assignment.title,
                kind="real" if is_real else "custom",
                real_year=assignment.real_year if is_real else None,
                real_paper=assignment.real_paper if is_real else None,
                question_count=real_count if is_real else (paper.question_count if paper is not None else 0),
                total_score=real_score if is_real else (float(paper.total_score) if paper is not None else 0.0),
                due_at=assignment.due_at,
                created_at=assignment.created_at,
                done_count=int(done_counts.get(assignment.id, 0)),
                member_count=int(member_counts.get(assignment.class_id, 0)),
                my_status="done" if submission is not None else "pending",
                my_submitted_at=submission.submitted_at if submission is not None else None,
                pending_grading=int(
                    pending_grading.get(
                        (assignment.class_id, assignment.real_year, assignment.real_paper), 0
                    )
                    if is_real
                    else 0
                ),
            )
        )
    return result


@router.post("/classes", response_model=ClassOut, summary="创建班级")
def create_class(
    payload: ClassCreateIn,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> ClassOut:
    name = payload.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="班级名称不能为空")
    description = (payload.description or "").strip() or None

    group = ClassGroup(
        name=name,
        description=description,
        invite_code=_new_invite_code(db),
        owner_id=user_id,
    )
    db.add(group)
    db.flush()
    # 创建者自动成为班级老师
    db.add(ClassMember(class_id=group.id, user_id=user_id, role="owner"))
    db.commit()
    db.refresh(group)
    return _class_out(db, group, "owner")


@router.get("/classes", response_model=list[ClassOut], summary="我所在与我创建的班级")
def list_classes(
    db: Session = Depends(get_db), user_id: int = Depends(require_user_id)
) -> list[ClassOut]:
    rows = db.execute(
        select(ClassGroup, ClassMember.role)
        .join(ClassMember, ClassMember.class_id == ClassGroup.id)
        .where(ClassMember.user_id == user_id)
        .order_by(ClassGroup.id.desc())
    ).all()
    return _class_outs(db, [(group, role) for group, role in rows])


@router.get("/classes/{class_id}", response_model=ClassDetailOut, summary="班级详情（成员与作业）")
def get_class_detail(
    class_id: int,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> ClassDetailOut:
    group = db.get(ClassGroup, class_id)
    if group is None:
        raise HTTPException(status_code=404, detail="班级不存在")
    role = _require_member(db, class_id, user_id)

    members = db.execute(
        select(ClassMember, User)
        .join(User, ClassMember.user_id == User.id)
        .where(ClassMember.class_id == class_id)
        .order_by(ClassMember.id)
    ).all()
    member_items = [
        ClassMemberOut(
            user_id=user.id, name=_user_name(user), role=member.role, joined_at=member.joined_at
        )
        for member, user in members
    ]

    # 截止时间为空的作业排在最后，其余按临近截止排序，同截止按创建时间倒序
    assignments = db.execute(
        select(Assignment)
        .where(Assignment.class_id == class_id)
        .order_by(
            Assignment.due_at.is_(None),
            Assignment.due_at.asc(),
            Assignment.created_at.desc(),
            Assignment.id.desc(),
        )
    ).scalars().all()

    base = _class_out(db, group, role)
    return ClassDetailOut(
        **base.model_dump(),
        members=member_items,
        assignments=_assignment_outs(db, list(assignments), user_id),
    )


@router.post("/classes/join", response_model=ClassOut, summary="凭邀请码加入班级")
def join_class(
    payload: JoinIn,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> ClassOut:
    code = payload.invite_code.strip().upper()
    group = None
    if code:
        group = db.execute(
            select(ClassGroup).where(ClassGroup.invite_code == code)
        ).scalars().first()
    if group is None:
        raise HTTPException(status_code=404, detail="邀请码不存在")
    if _member_role(db, group.id, user_id) is not None:
        raise HTTPException(status_code=409, detail="你已经加入该班级")

    db.add(ClassMember(class_id=group.id, user_id=user_id, role="student"))
    db.commit()
    db.refresh(group)
    return _class_out(db, group, "student")


@router.post(
    "/classes/{class_id}/assignments", response_model=AssignmentOut, summary="按试卷布置作业"
)
def create_assignment(
    class_id: int,
    payload: AssignmentCreateIn,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> AssignmentOut:
    group = db.get(ClassGroup, class_id)
    if group is None:
        raise HTTPException(status_code=404, detail="班级不存在")
    role = _require_member(db, class_id, user_id)
    if role != "owner":
        raise HTTPException(status_code=403, detail="只有班级创建者可以布置作业")

    has_paper = payload.paper_id is not None
    real_paper = (payload.real_paper or "").strip()
    has_real = payload.real_year is not None or bool(real_paper)
    # 自建试卷与真题卷二选一：同时给或都不给都视为参数错误
    if has_paper and has_real:
        raise HTTPException(status_code=400, detail="自建试卷与真题卷只能二选一")
    if not has_paper and not has_real:
        raise HTTPException(status_code=400, detail="请选择自建试卷或填写真题卷年份与卷名")

    created_title = (payload.title or "").strip()
    if has_paper:
        paper = db.get(Paper, payload.paper_id)
        if paper is None:
            raise HTTPException(status_code=404, detail="试卷不存在")
        assignment = Assignment(
            class_id=class_id,
            paper_id=paper.id,
            kind="custom",
            # 标题留空时沿用试卷标题
            title=(created_title or paper.title)[:128],
            due_at=payload.due_at,
            created_by=user_id,
        )
    else:
        if payload.real_year is None or not real_paper:
            raise HTTPException(status_code=400, detail="真题卷需同时提供年份与卷名")
        exists = db.execute(
            select(Question.id)
            .where(Question.year == payload.real_year, Question.paper == real_paper)
            .limit(1)
        ).first()
        if exists is None:
            raise HTTPException(status_code=404, detail="试卷不存在")
        assignment = Assignment(
            class_id=class_id,
            paper_id=None,
            kind="real",
            real_year=payload.real_year,
            real_paper=real_paper,
            title=(created_title or f"{payload.real_year}-{real_paper}")[:128],
            due_at=payload.due_at,
            created_by=user_id,
        )
    db.add(assignment)
    db.commit()
    db.refresh(assignment)
    return _assignment_outs(db, [assignment], user_id)[0]


@router.get("/assignments", response_model=list[AssignmentOut], summary="我的作业列表")
def list_assignments(
    db: Session = Depends(get_db), user_id: int = Depends(require_user_id)
) -> list[AssignmentOut]:
    class_ids = db.execute(
        select(ClassMember.class_id).where(ClassMember.user_id == user_id)
    ).scalars().all()
    if not class_ids:
        return []
    assignments = db.execute(
        select(Assignment)
        .where(Assignment.class_id.in_(class_ids))
        .order_by(
            Assignment.due_at.is_(None),
            Assignment.due_at.asc(),
            Assignment.created_at.desc(),
            Assignment.id.desc(),
        )
    ).scalars().all()
    return _assignment_outs(db, list(assignments), user_id)


@router.get(
    "/assignments/{assignment_id}", response_model=AssignmentDetailOut, summary="作业详情与提交名单"
)
def get_assignment_detail(
    assignment_id: int,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> AssignmentDetailOut:
    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(status_code=404, detail="作业不存在")
    _require_member(db, assignment.class_id, user_id)

    rows = db.execute(
        select(AssignmentSubmission, User)
        .outerjoin(User, AssignmentSubmission.user_id == User.id)
        .where(AssignmentSubmission.assignment_id == assignment_id)
        .order_by(AssignmentSubmission.submitted_at.asc())
    ).all()
    submissions = [
        SubmissionOut(
            user_id=submission.user_id,
            user_name=_user_name(user),
            note=submission.note,
            duration=submission.duration,
            submitted_at=submission.submitted_at,
        )
        for submission, user in rows
    ]
    submitted_ids = {submission.user_id for submission, _ in rows}

    members = db.execute(
        select(ClassMember, User)
        .join(User, ClassMember.user_id == User.id)
        .where(ClassMember.class_id == assignment.class_id)
        .order_by(ClassMember.id)
    ).all()
    pending_members = [
        PendingMemberOut(user_id=user.id, name=_user_name(user), role=member.role)
        for member, user in members
        if user.id not in submitted_ids
    ]

    base = _assignment_outs(db, [assignment], user_id)[0]
    return AssignmentDetailOut(
        **base.model_dump(), submissions=submissions, pending_members=pending_members
    )


@router.post(
    "/assignments/{assignment_id}/submit",
    response_model=SubmissionOut,
    summary="标记作业完成（重复提交覆盖）",
)
def submit_assignment(
    assignment_id: int,
    payload: SubmissionIn,
    db: Session = Depends(get_db),
    user_id: int = Depends(require_user_id),
) -> SubmissionOut:
    assignment = db.get(Assignment, assignment_id)
    if assignment is None:
        raise HTTPException(status_code=404, detail="作业不存在")
    _require_member(db, assignment.class_id, user_id)

    submission = db.execute(
        select(AssignmentSubmission).where(
            AssignmentSubmission.assignment_id == assignment_id,
            AssignmentSubmission.user_id == user_id,
        )
    ).scalars().first()
    if submission is None:
        submission = AssignmentSubmission(assignment_id=assignment_id, user_id=user_id)
        db.add(submission)
    # 重复提交覆盖备注、用时与提交时间
    submission.note = (payload.note or "").strip() or None
    submission.duration = payload.duration
    submission.submitted_at = datetime.now()
    db.commit()
    db.refresh(submission)

    user = db.get(User, user_id)
    return SubmissionOut(
        user_id=submission.user_id,
        user_name=_user_name(user),
        note=submission.note,
        duration=submission.duration,
        submitted_at=submission.submitted_at,
    )
