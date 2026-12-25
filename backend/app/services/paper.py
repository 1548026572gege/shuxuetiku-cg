from decimal import Decimal

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.core.constants import QUESTION_TYPES
from app.models.knowledge import KnowledgePoint
from app.models.paper import Paper, PaperItem
from app.models.question import Question
from app.schemas.paper import AssembleDraft, AssembleDraftSection, AssembleRequest, PaperCreate
from app.schemas.question import QuestionBrief
from app.services.knowledge import get_descendant_ids

DEFAULT_SCORE: dict[int, float] = {1: 5.0, 2: 5.0, 3: 5.0, 4: 12.0, 5: 10.0, 6: 10.0}

SECTION_ORDER: dict[int, int] = {1: 1, 2: 2, 3: 3, 5: 4, 6: 5, 4: 6}


def default_score(question_type: int) -> float:
    return DEFAULT_SCORE.get(question_type, 5.0)


def _base_conditions(db: Session, request: AssembleRequest) -> list:
    conditions = [Question.status == 2]
    if request.origins:
        conditions.append(Question.origin.in_(request.origins))
    if request.year_from is not None:
        conditions.append(Question.year >= request.year_from)
    if request.year_to is not None:
        conditions.append(Question.year <= request.year_to)
    if request.paper:
        conditions.append(Question.paper == request.paper)
    if request.difficulty_min is not None:
        conditions.append(Question.difficulty >= request.difficulty_min)
    if request.difficulty_max is not None:
        conditions.append(Question.difficulty <= request.difficulty_max)
    if request.kp_ids:
        ids: set[int] = set()
        for kp_id in request.kp_ids:
            ids.update(get_descendant_ids(db, kp_id))
        conditions.append(
            or_(
                Question.primary_kp_id.in_(ids),
                Question.knowledge_points.any(KnowledgePoint.id.in_(ids)),
            )
        )
    return conditions


def assemble_draft(db: Session, request: AssembleRequest) -> AssembleDraft:
    conditions = _base_conditions(db, request)
    used_ids: set[int] = set()
    sections: list[AssembleDraftSection] = []
    warnings: list[str] = []

    for section in request.sections:
        if section.count <= 0:
            continue
        type_label = QUESTION_TYPES.get(section.question_type, "其他题")
        stmt = select(Question).where(
            *conditions,
            Question.question_type == section.question_type,
        )
        if used_ids:
            stmt = stmt.where(Question.id.not_in(used_ids))
        rows = (
            db.execute(
                stmt.order_by(func.random())
                .limit(section.count)
                .options(selectinload(Question.primary_kp), selectinload(Question.tags))
            )
            .scalars()
            .all()
        )
        if len(rows) < section.count:
            warnings.append(f"{type_label}题量不足：需要 {section.count} 道，题库中仅有 {len(rows)} 道可用")
        used_ids.update(question.id for question in rows)
        sections.append(
            AssembleDraftSection(
                question_type=section.question_type,
                type_label=type_label,
                score_per_question=section.score_per_question or default_score(section.question_type),
                requested=section.count,
                questions=[QuestionBrief.model_validate(question) for question in rows],
            )
        )

    sections.sort(key=lambda item: SECTION_ORDER.get(item.question_type, 9))
    total_score = sum(
        len(section.questions) * section.score_per_question for section in sections
    )
    return AssembleDraft(
        title=request.title,
        subtitle=request.subtitle,
        stage=request.stage,
        duration=request.duration,
        question_count=len(used_ids),
        total_score=round(total_score, 1),
        sections=sections,
        warnings=warnings,
        config=request.model_dump(exclude_none=True),
    )


def recalc_paper(paper: Paper) -> None:
    paper.question_count = len(paper.items)
    paper.total_score = Decimal(str(round(sum(float(item.score or 0) for item in paper.items), 1)))


def create_paper(db: Session, payload: PaperCreate, user_id: int) -> Paper:
    question_ids = [item.question_id for item in payload.items]
    questions = {
        question.id: question
        for question in db.execute(select(Question).where(Question.id.in_(question_ids))).scalars()
    }
    paper = Paper(
        title=payload.title,
        subtitle=payload.subtitle,
        stage=payload.stage,
        duration=payload.duration,
        config=payload.config,
        created_by=user_id,
    )
    for index, item in enumerate(payload.items, start=1):
        question = questions.get(item.question_id)
        if question is None:
            continue
        paper.items.append(
            PaperItem(
                question_id=question.id,
                question_type=question.question_type,
                section_order=SECTION_ORDER.get(question.question_type, 9),
                order_no=index,
                score=item.score if item.score is not None else default_score(question.question_type),
            )
        )
    recalc_paper(paper)
    db.add(paper)
    db.commit()
    db.refresh(paper)
    return paper


def load_paper(db: Session, paper_id: int) -> Paper | None:
    stmt = (
        select(Paper)
        .where(Paper.id == paper_id)
        .options(
            selectinload(Paper.items).selectinload(PaperItem.question).selectinload(Question.primary_kp),
            selectinload(Paper.items).selectinload(PaperItem.question).selectinload(Question.tags),
        )
    )
    return db.execute(stmt).scalars().first()
