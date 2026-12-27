"""删除同一套卷的命名别名副本（如「新高考Ⅰ卷」与「新高考I卷」），并迁移引用。

2021 / 2022 新高考卷早期以「新高考Ⅰ卷」的名字导入过 4 道题，后来又按「新高考I卷」
全量导入，导致同题出现两份、卷库里多出一套只有 2 道题的残卷。本脚本把这 4 道题的
作答、错题、收藏、组卷、关联、考点等引用迁移到全量卷的对应题，再删除残卷题目。

用法：
    python scripts/dedupe_alias_papers.py            # 预览
    python scripts/dedupe_alias_papers.py --apply    # 写库
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import delete, insert, select, update  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.db.base import Base, SessionLocal, engine  # noqa: E402
from app.models.associations import question_kp  # noqa: E402
from app.models.learning import Favorite, UserAnswer, WrongQuestion  # noqa: E402
from app.models.paper import PaperItem  # noqa: E402
from app.models.question import Question, QuestionFigure, QuestionRelation  # noqa: E402

# 残卷题号 → 全量卷题号
ALIAS_PAIRS: dict[str, str] = {
    "2022-新高考Ⅰ卷-01": "2022-新高考I-01",
    "2022-新高考Ⅰ卷-02": "2022-新高考I-02",
    "2021-新高考Ⅰ卷-01": "2021-新高考I-01",
    "2021-新高考Ⅰ卷-13": "2021-新高考I-13",
}


def main() -> int:
    parser = argparse.ArgumentParser(description="删除命名别名卷的重复题目并迁移引用")
    parser.add_argument("--apply", action="store_true", help="写入数据库")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        for alias_code, canonical_code in ALIAS_PAIRS.items():
            stray = db.scalar(select(Question).where(Question.code == alias_code))
            canonical = db.scalar(select(Question).where(Question.code == canonical_code))
            if stray is None or canonical is None:
                print(f"跳过 {alias_code}：找不到残卷题或全量卷题")
                continue
            print(f"{alias_code}(id={stray.id}) -> {canonical_code}(id={canonical.id})")
            if not args.apply:
                continue

            db.execute(
                update(UserAnswer)
                .where(UserAnswer.question_id == stray.id)
                .values(question_id=canonical.id)
            )
            for model, unique in ((WrongQuestion, ("user_id",)), (Favorite, ("user_id",))):
                rows = db.scalars(
                    select(model).where(model.question_id == stray.id)
                ).all()
                for row in rows:
                    exists = db.scalar(
                        select(model).where(
                            model.question_id == canonical.id,
                            model.user_id == row.user_id,
                        )
                    )
                    if exists:
                        db.delete(row)
                    else:
                        row.question_id = canonical.id

            rows = db.scalars(select(PaperItem).where(PaperItem.question_id == stray.id)).all()
            for row in rows:
                exists = db.scalar(
                    select(PaperItem).where(
                        PaperItem.paper_id == row.paper_id,
                        PaperItem.question_id == canonical.id,
                    )
                )
                if exists:
                    db.delete(row)
                else:
                    row.question_id = canonical.id

            db.execute(
                update(QuestionRelation)
                .where(QuestionRelation.from_question_id == stray.id)
                .values(from_question_id=canonical.id)
            )
            db.execute(
                update(QuestionRelation)
                .where(QuestionRelation.to_question_id == stray.id)
                .values(to_question_id=canonical.id)
            )

            stray_kps = set(
                db.scalars(
                    select(question_kp.c.knowledge_point_id).where(
                        question_kp.c.question_id == stray.id
                    )
                ).all()
            )
            canonical_kps = set(
                db.scalars(
                    select(question_kp.c.knowledge_point_id).where(
                        question_kp.c.question_id == canonical.id
                    )
                ).all()
            )
            missing = [
                {"question_id": canonical.id, "knowledge_point_id": kp_id}
                for kp_id in stray_kps - canonical_kps
            ]
            if missing:
                db.execute(insert(question_kp), missing)
            db.execute(delete(question_kp).where(question_kp.c.question_id == stray.id))
            db.execute(delete(QuestionFigure).where(QuestionFigure.question_id == stray.id))
            db.delete(stray)

        if args.apply:
            db.commit()
            print("已提交")
        else:
            print("预览模式：未写库，确认后加 --apply")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
