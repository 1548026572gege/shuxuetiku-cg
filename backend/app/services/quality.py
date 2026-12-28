"""题目质量看板与难度校准统计。

统计口径：
- 只统计已发布题目（`question.status = 2`），与首页题量、题库检索口径一致；
- 「客观作答」指 `user_answer.is_correct` 非空的记录（解答题待人工批改时为空，不计入）；
- 实测正确率 = 正确条数 / 客观作答条数；样本门槛 3 条用于「有实测正确率的题」统计，5 条用于难度校准；
- 异常清单只读：返回题号、题干摘要与原因，不改写题目数据。
"""

from __future__ import annotations

import re

from sqlalchemy import case, func, or_, select
from sqlalchemy.orm import Session

from app.core.constants import QUESTION_TYPES
from app.models.learning import UserAnswer
from app.models.question import Question, QuestionFigure
from app.services.audit import add_version

# 已发布状态，与 constants.QUESTION_STATUS 对应
PUBLISHED = 2
# 客观题题型：单选、多选、填空，与 services.judge 的判分范围一致
OBJECTIVE_TYPES = (1, 2, 3)
CHOICE_TYPES = (1, 2)
FILL_TYPE = 3
# 答案里算作「有字母」的区间，与 judge 的判断一致
ANSWER_LETTER = re.compile(r"[A-E]")
# 填空题答案里的占位说法：出现即无法与作答比对
PLACEHOLDER_ANSWERS = ("见解析", "见答案", "答案见", "无答案", "略")

# 题干摘要长度
STEM_LIMIT = 80
# 「有实测正确率」与「可校准」的最小客观作答样本数
MEASURE_MIN = 3
CALIBRATE_MIN = 5
# 解析去空白后的最短字数
SHORT_ANALYSIS_MIN = 20
# 导入/排版残留标记：题干里出现即视为脏数据
RESIDUE_MARKERS = ("\\FigureLayoutDeclare", "{circlelist}", "{img/", "{[")
# 题干提到配图的说法
FIGURE_WORDS = ("如图", "图所示")
# 上游把选项写成图片占位符时残留的文本，如 "[width=0.15 ]"
IMAGE_PLACEHOLDER = re.compile(r"^\[[^\]]*\]$")
# 源卷本身选项重复/缺失、需对照原件修正的题：暂不计入异常，避免反复报警
OPTION_ANOMALY_EXCEPTIONS: dict[str, str] = {
    "1986-广东卷理-25": "选项为图片且原图缺失（五选项题，答案为 E）",
    "1995-全国卷理-14": "源卷 A/C 选项重复（均为 c(1-e)/(1-e cosθ)），待原件核对",
    "2003-粤桂-10": "源卷 B/D 选项重复且无正确项，待原件核对",
    "2007-四川卷理-01": "源卷 B/D 选项重复（均为 1），正确答案为 A",
    "2010-安徽卷秋文-10": "源卷 A/B 选项重复（均为 3/18），待原件核对",
    "2023-全国乙卷理-05": "源卷 A/D 选项重复（均为 1/2），答案与选项失配，待原件核对",
}
# 同一套卷内题干重复、但源卷本身把同一题排了两次的例外：保留题号，待原件核对
DUPLICATE_STEM_EXCEPTIONS: dict[str, str] = {
    "2003-天津卷文-04": "源卷第 4 题与第 2 题内容完全相同，原件第 4 题缺失，待核对",
}
# 归一化题干/解析时去掉的空白字符（含全角空格与不换行空格）
SPACE_CHARS = (" ", "\n", "\r", "\t", "\u3000", "\u00a0")
# 难度与实测明显不符的判定：简单题正确率过低，难题正确率过高
MISMATCH_EASY_MAX = 2
MISMATCH_EASY_RATE = 0.35
MISMATCH_HARD_MIN = 4
MISMATCH_HARD_RATE = 0.85
# 校准写入版本快照时的说明
CALIBRATE_NOTE = "按实测正确率校准难度"

# 异常类型与中文名，前端下拉与路由校验共用
ISSUE_KINDS: dict[str, str] = {
    "no_answer": "缺答案",
    "no_analysis": "缺解析",
    "short_analysis": "解析过短",
    "option_anomaly": "选项异常",
    "stem_residue": "题干残留标记",
    "figure_missing": "缺配图",
    "difficulty_mismatch": "难度与实测不符",
    "duplicate_stem": "题干重复",
    "answer_unmachineable": "答案不可机判",
}


def issue_kind_pattern() -> str:
    """拼出 kind 校验用的正则（非法值由 FastAPI 直接返回 422）。"""
    return f"^({'|'.join(ISSUE_KINDS)})$"


def _clip(text: str | None, limit: int = STEM_LIMIT) -> str:
    """压缩空白后按字数截断，超出部分用省略号代替。"""
    value = " ".join((text or "").split())
    return value if len(value) <= limit else f"{value[:limit]}…"


def _nospace(column):
    """去掉字符串里的空白字符，用于题干去重与解析字数判定。"""
    expr = column
    for char in SPACE_CHARS:
        expr = func.replace(expr, char, "")
    return expr


def _published(*conditions):
    return (Question.status == PUBLISHED, *conditions)


def _accuracy_row():
    """按题聚合客观作答：样本数与正确数。"""
    return (
        select(
            UserAnswer.question_id.label("question_id"),
            func.count().label("sample"),
            func.sum(case((UserAnswer.is_correct.is_(True), 1), else_=0)).label("correct"),
        )
        .where(UserAnswer.is_correct.is_not(None))
        .group_by(UserAnswer.question_id)
    )


def _suggest_difficulty(accuracy: float) -> int:
    """实测正确率映射建议难度：越容易建议难度越小。"""
    if accuracy >= 0.85:
        return 1
    if accuracy >= 0.7:
        return 2
    if accuracy >= 0.5:
        return 3
    if accuracy >= 0.3:
        return 4
    return 5


def overview(db: Session) -> dict:
    """题库质量概况：题量、难度/题型分布、年份与配图覆盖、缺失项与实测样本。"""
    difficulty_rows = db.execute(
        select(Question.difficulty, func.count())
        .where(Question.status == PUBLISHED)
        .group_by(Question.difficulty)
    ).all()
    difficulty_counts = {row[0]: row[1] for row in difficulty_rows}
    question_total = sum(difficulty_counts.values())
    difficulty_dist = [
        {"difficulty": level, "count": difficulty_counts.get(level, 0)}
        for level in range(1, 6)
    ]

    type_rows = db.execute(
        select(Question.question_type, func.count())
        .where(Question.status == PUBLISHED)
        .group_by(Question.question_type)
        .order_by(Question.question_type)
    ).all()
    type_dist = [
        {
            "question_type": question_type,
            "label": QUESTION_TYPES.get(question_type, "未标注"),
            "count": count,
        }
        for question_type, count in type_rows
    ]

    year_rows = db.execute(
        select(Question.year, func.count())
        .where(Question.status == PUBLISHED, Question.year.is_not(None))
        .group_by(Question.year)
        .order_by(Question.year)
    ).all()
    years = [row[0] for row in year_rows]
    if years:
        min_year, max_year = years[0], years[-1]
        known = set(years)
        empty_years = [year for year in range(min_year, max_year + 1) if year not in known]
    else:
        min_year, max_year, empty_years = None, None, []

    with_figure = db.execute(
        select(func.count(func.distinct(QuestionFigure.question_id)))
        .join(Question, Question.id == QuestionFigure.question_id)
        .where(Question.status == PUBLISHED)
    ).scalar_one()

    missing = db.execute(
        select(
            func.sum(
                case(
                    (or_(Question.answer.is_(None), func.trim(Question.answer) == ""), 1),
                    else_=0,
                )
            ),
            func.sum(
                case(
                    (or_(Question.analysis.is_(None), func.trim(Question.analysis) == ""), 1),
                    else_=0,
                )
            ),
            func.sum(case((Question.primary_kp_id.is_(None), 1), else_=0)),
        ).where(Question.status == PUBLISHED)
    ).one()

    answered_questions = db.execute(
        select(func.count(func.distinct(UserAnswer.question_id)))
        .join(Question, Question.id == UserAnswer.question_id)
        .where(Question.status == PUBLISHED, UserAnswer.is_correct.is_not(None))
    ).scalar_one()
    measured_sub = (
        _accuracy_row().having(func.count() >= MEASURE_MIN).subquery()
    )
    measured_questions = db.execute(
        select(func.count()).select_from(measured_sub)
    ).scalar_one()

    # 客观题可机判率：判分逻辑能拿到对错的题占比，衡量「作答即可自动批改」
    objective_rows, _ = _objective_rows(db)
    figures: dict[int, list[str]] = {}
    for question_id, url in db.execute(
        select(QuestionFigure.question_id, QuestionFigure.url)
    ).all():
        figures.setdefault(question_id, []).append(url)
    objective_total = len(objective_rows)
    machineable = sum(
        1
        for question_id, _code, question_type, answer, options in objective_rows
        if _answer_issue(
            question_type, answer, options, _is_image_options(options, figures.get(question_id, []))
        )
        is None
    )

    return {
        "question_total": question_total,
        "difficulty_dist": difficulty_dist,
        "type_dist": type_dist,
        "year_coverage": {
            "min": min_year,
            "max": max_year,
            "years": years,
            "empty_years": empty_years,
        },
        "figure_coverage": {
            "with_figure": with_figure,
            "ratio": round(with_figure / question_total, 4) if question_total else 0.0,
        },
        "answer_missing": int(missing[0] or 0),
        "analysis_missing": int(missing[1] or 0),
        "kp_unlinked": int(missing[2] or 0),
        "answer_stats": {
            "answered_questions": answered_questions,
            "measured_questions": measured_questions,
        },
        "answer_machineable": {
            "objective_total": objective_total,
            "machineable": machineable,
            "unmachineable": objective_total - machineable,
            "ratio": round(machineable / objective_total, 4) if objective_total else 0.0,
        },
    }


def _paginate(db: Session, stmt, page: int, page_size: int, reason_of) -> dict:
    """按统一结构分页：总数用子查询统计，列表只取当前页。"""
    total = db.execute(select(func.count()).select_from(stmt.subquery())).scalar_one()
    rows = db.execute(stmt.offset((page - 1) * page_size).limit(page_size)).all()
    items = [
        {
            "question_id": row[0],
            "code": row[1],
            "stem_excerpt": _clip(row[2]),
            "reason": reason_of(dict(row._mapping)),
        }
        for row in rows
    ]
    return {"items": items, "total": int(total), "page": page, "page_size": page_size}


def _option_texts(options: list | None) -> list[str]:
    texts: list[str] = []
    for option in options or []:
        text = str(option.get("text") or "").strip() if isinstance(option, dict) else str(option).strip()
        texts.append(text)
    return texts


def _is_image_options(options: list | None, figure_urls: list[str]) -> bool:
    """有配图且选项文本全为空或图片占位符时，视为「选项是图片」（三视图、图象选择题）。"""
    if not figure_urls:
        return False
    texts = _option_texts(options)
    return all(not text or IMAGE_PLACEHOLDER.match(text) for text in texts)


def _option_anomaly_reason(options: list | None, image_options: bool = False) -> str | None:
    """单选题选项异常：数量不为 4 或 5、文本为空或文本重复；选项为图片的题跳过。"""
    if not options:
        return None if image_options else "缺少选项"
    if image_options:
        return None
    if len(options) not in (4, 5):
        return f"选项数 {len(options)}（单选应为 4 或 5）"
    texts = ["".join(text.split()) for text in _option_texts(options)]
    empty_keys = [
        str(options[index].get("key") or chr(ord("A") + index))
        for index, text in enumerate(texts)
        if not text
    ]
    if empty_keys:
        return f"选项文本为空：{'、'.join(empty_keys)}"
    repeated = sorted({texts[index] for index in range(len(texts)) if texts.count(texts[index]) > 1})
    if repeated:
        keys = [
            str(options[index].get("key") or chr(ord("A") + index))
            for index in range(len(options))
            if texts[index] in repeated
        ]
        return f"选项文本重复：{'、'.join(keys)}"
    return None


def _option_anomaly(db: Session, page: int, page_size: int) -> dict:
    """选项异常要在 Python 里比对选项文本，先取回全部单选题再按页切片。"""
    rows = db.execute(
        select(Question.id, Question.code, Question.stem, Question.options)
        .where(Question.status == PUBLISHED, Question.question_type == 1)
        .order_by(Question.id)
    ).all()
    figures: dict[int, list[str]] = {}
    for question_id, url in db.execute(
        select(QuestionFigure.question_id, QuestionFigure.url)
    ).all():
        figures.setdefault(question_id, []).append(url)
    items = []
    for question_id, code, stem, options in rows:
        if code in OPTION_ANOMALY_EXCEPTIONS:
            continue
        image_options = _is_image_options(options, figures.get(question_id, []))
        reason = _option_anomaly_reason(options, image_options)
        if reason is None:
            continue
        items.append(
            {
                "question_id": question_id,
                "code": code,
                "stem_excerpt": _clip(stem),
                "reason": reason,
            }
        )
    start = (page - 1) * page_size
    return {
        "items": items[start : start + page_size],
        "total": len(items),
        "page": page,
        "page_size": page_size,
    }


def _duplicate_stem(db: Session, page: int, page_size: int) -> dict:
    """同一套卷内题干重复的题。

    跨卷别的同题（文理共用题、同题多省使用、旧卷互相选录）属于正常命题复用，
    不应当作数据缺陷，因此判重口径限定为「同一年 + 同一卷别」。
    """
    rows = db.execute(
        select(Question.id, Question.code, Question.year, Question.paper, Question.stem)
        .where(Question.status == PUBLISHED)
        .order_by(Question.id)
    ).all()
    buckets: dict[tuple, list] = {}
    for row in rows:
        key = (row.year, row.paper, _nospace(row.stem))
        buckets.setdefault(key, []).append(row)

    items: list[dict] = []
    for group in buckets.values():
        if len(group) < 2:
            continue
        kept = [row for row in group if row.code not in DUPLICATE_STEM_EXCEPTIONS]
        if len(kept) < 2:
            continue
        for row in kept:
            items.append(
                {
                    "question_id": row.id,
                    "code": row.code,
                    "stem_excerpt": _clip(row.stem),
                    "reason": f"同一试卷内题干重复 {len(group)} 次",
                }
            )
    items.sort(key=lambda item: item["question_id"])
    start = (page - 1) * page_size
    return {
        "items": items[start : start + page_size],
        "total": len(items),
        "page": page,
        "page_size": page_size,
    }


def _objective_rows(db: Session, with_stem: bool = False) -> tuple[list, set[int]]:
    """客观题的答案相关字段，外加有配图的题号集合（判断选项是否为图片）。"""
    columns = [Question.id, Question.code, Question.question_type, Question.answer, Question.options]
    if with_stem:
        columns.append(Question.stem)
    rows = db.execute(
        select(*columns)
        .where(Question.status == PUBLISHED, Question.question_type.in_(OBJECTIVE_TYPES))
        .order_by(Question.id)
    ).all()
    figure_ids = set(db.scalars(select(QuestionFigure.question_id)).all())
    return rows, figure_ids


def _answer_issue(
    question_type: int, answer: str | None, options: list | None, image_options: bool
) -> str | None:
    """客观题答案能否机判：返回原因，可机判返回 None。"""
    text = (answer or "").strip()
    if question_type in CHOICE_TYPES:
        if not options and not image_options:
            return "选择题无选项"
        if not ANSWER_LETTER.search(text.upper()):
            return "答案不是选项字母"
        return None
    if not text:
        return "答案为空"
    if any(word in text for word in PLACEHOLDER_ANSWERS):
        return "答案为「见解析」等占位"
    return None


def _answer_unmachineable(db: Session, page: int, page_size: int) -> dict:
    """答案不可机判的客观题清单：判分逻辑拿不到对错，需补答案或改题型。"""
    rows, _ = _objective_rows(db, with_stem=True)
    figures: dict[int, list[str]] = {}
    for question_id, url in db.execute(
        select(QuestionFigure.question_id, QuestionFigure.url)
    ).all():
        figures.setdefault(question_id, []).append(url)
    items = []
    for question_id, code, question_type, answer, options, stem in rows:
        image_options = _is_image_options(options, figures.get(question_id, []))
        reason = _answer_issue(question_type, answer, options, image_options)
        if reason is None:
            continue
        items.append(
            {
                "question_id": question_id,
                "code": code,
                "stem_excerpt": _clip(stem),
                "reason": reason,
            }
        )
    start = (page - 1) * page_size
    return {
        "items": items[start : start + page_size],
        "total": len(items),
        "page": page,
        "page_size": page_size,
    }


def issue_list(db: Session, kind: str, page: int = 1, page_size: int = 20) -> dict:
    """异常清单：按类型分页返回题号、题干摘要与原因。"""
    if kind not in ISSUE_KINDS:
        raise ValueError(f"未知的异常类型：{kind}")

    if kind == "option_anomaly":
        return _option_anomaly(db, page, page_size)
    if kind == "duplicate_stem":
        return _duplicate_stem(db, page, page_size)
    if kind == "answer_unmachineable":
        return _answer_unmachineable(db, page, page_size)

    if kind == "no_answer":
        stmt = (
            select(Question.id, Question.code, Question.stem)
            .where(*_published(or_(Question.answer.is_(None), func.trim(Question.answer) == "")))
            .order_by(Question.id)
        )
        return _paginate(db, stmt, page, page_size, lambda _row: "答案为空")

    if kind == "no_analysis":
        stmt = (
            select(Question.id, Question.code, Question.stem)
            .where(*_published(or_(Question.analysis.is_(None), func.trim(Question.analysis) == "")))
            .order_by(Question.id)
        )
        return _paginate(db, stmt, page, page_size, lambda _row: "解析为空")

    if kind == "short_analysis":
        length = func.length(_nospace(Question.analysis))
        stmt = (
            select(Question.id, Question.code, Question.stem)
            .where(
                *_published(
                    Question.analysis.is_not(None),
                    length > 0,
                    length < SHORT_ANALYSIS_MIN,
                )
            )
            .order_by(Question.id)
        )
        return _paginate(
            db,
            stmt,
            page,
            page_size,
            lambda _row: f"解析去空白后不足 {SHORT_ANALYSIS_MIN} 字",
        )

    if kind == "stem_residue":
        stmt = (
            select(Question.id, Question.code, Question.stem)
            .where(*_published(or_(*[Question.stem.contains(marker) for marker in RESIDUE_MARKERS])))
            .order_by(Question.id)
        )

        def residue_reason(row: dict) -> str:
            found = [marker for marker in RESIDUE_MARKERS if marker in (row["stem"] or "")]
            return f"题干含残留标记：{'、'.join(found)}"

        return _paginate(db, stmt, page, page_size, residue_reason)

    if kind == "figure_missing":
        stmt = (
            select(Question.id, Question.code, Question.stem)
            .where(
                *_published(
                    or_(*[Question.stem.contains(word) for word in FIGURE_WORDS]),
                    Question.id.not_in(select(QuestionFigure.question_id)),
                )
            )
            .order_by(Question.id)
        )
        return _paginate(db, stmt, page, page_size, lambda _row: "题干提到配图但无配图记录")

    # difficulty_mismatch：样本 ≥5 且难度与实测正确率明显不符
    accuracy = _accuracy_row().having(func.count() >= CALIBRATE_MIN).subquery()
    stmt = (
        select(
            Question.id,
            Question.code,
            Question.stem,
            Question.difficulty,
            accuracy.c.sample,
            accuracy.c.correct,
        )
        .join(accuracy, accuracy.c.question_id == Question.id)
        .where(
            *_published(
                or_(
                    (Question.difficulty <= MISMATCH_EASY_MAX)
                    & (accuracy.c.correct * 1.0 / accuracy.c.sample < MISMATCH_EASY_RATE),
                    (Question.difficulty >= MISMATCH_HARD_MIN)
                    & (accuracy.c.correct * 1.0 / accuracy.c.sample > MISMATCH_HARD_RATE),
                )
            )
        )
        .order_by(Question.id)
    )

    def mismatch_reason(row: dict) -> str:
        rate = row["correct"] / row["sample"] if row["sample"] else 0.0
        return f"难度 {row['difficulty']}，实测正确率 {round(rate * 100)}%（样本 {row['sample']}）"

    return _paginate(db, stmt, page, page_size, mismatch_reason)


def difficulty_suggestions(db: Session, limit: int = 50) -> list[dict]:
    """按实测正确率给出难度建议：只返回建议与当前难度不同的题，样本多的排前面。"""
    accuracy = _accuracy_row().having(func.count() >= CALIBRATE_MIN).subquery()
    rows = db.execute(
        select(
            Question.id,
            Question.code,
            Question.difficulty,
            accuracy.c.sample,
            accuracy.c.correct,
        )
        .join(accuracy, accuracy.c.question_id == Question.id)
        .where(Question.status == PUBLISHED)
        .order_by(accuracy.c.sample.desc(), Question.id)
    ).all()

    items: list[dict] = []
    for question_id, code, difficulty, sample, correct in rows:
        rate = correct / sample if sample else 0.0
        suggested = _suggest_difficulty(rate)
        if suggested == difficulty:
            continue
        items.append(
            {
                "question_id": question_id,
                "code": code,
                "current": difficulty,
                "suggested": suggested,
                "accuracy": round(rate, 3),
                "sample": sample,
            }
        )
    return items[:limit]


def _measured(db: Session, question_ids: list[int]) -> dict[int, tuple[Question, int, int]]:
    """取指定题目中样本足够的实测数据：题目、正确数、样本数。"""
    if not question_ids:
        return {}
    accuracy = _accuracy_row().having(func.count() >= CALIBRATE_MIN).subquery()
    rows = db.execute(
        select(Question, accuracy.c.sample, accuracy.c.correct)
        .join(accuracy, accuracy.c.question_id == Question.id)
        .where(Question.status == PUBLISHED, Question.id.in_(question_ids))
    ).all()
    return {question.id: (question, int(correct or 0), int(sample)) for question, sample, correct in rows}


def calibrate(
    db: Session,
    question_ids: list[int],
    dry_run: bool = True,
    editor_id: int | None = None,
) -> dict:
    """按实测正确率校准难度；dry_run 只返回新旧对照，正式执行时给每题写一条版本快照。"""
    ids = list(dict.fromkeys(question_ids))
    measured = _measured(db, ids)

    planned: list[tuple[Question, int, int]] = []
    skipped = 0
    for question_id in ids:
        row = measured.get(question_id)
        if row is None:
            # 题目不存在、未发布或客观样本不足，都不参与校准
            skipped += 1
            continue
        question, correct, sample = row
        rate = correct / sample if sample else 0.0
        suggested = _suggest_difficulty(rate)
        if suggested == question.difficulty:
            skipped += 1
            continue
        planned.append((question, question.difficulty, suggested))

    if not dry_run:
        for question, _old, suggested in planned:
            question.difficulty = suggested
            db.flush()
            add_version(db, question, editor_id, CALIBRATE_NOTE)
        db.flush()

    return {
        "updated": 0 if dry_run else len(planned),
        "skipped": skipped,
        "changes": [
            {
                "question_id": question.id,
                "code": question.code,
                "old": old,
                "new": suggested,
            }
            for question, old, suggested in planned
        ],
    }
