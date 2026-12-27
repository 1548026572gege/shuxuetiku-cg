"""为全部「第三级考点且题量 ≥ 30」批量生成专题课程初稿，幂等。

用法：
    python scripts/seed_lessons.py            # 已有课程跳过
    python scripts/seed_lessons.py --overwrite  # 覆盖已有课程
    python scripts/seed_lessons.py --min-questions 50
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.db.base import Base, SessionLocal, engine  # noqa: E402
from app.models.knowledge import KnowledgePoint  # noqa: E402
from app.services.lesson_gen import generate_lesson, subtree_question_counts  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="批量生成专题课程初稿")
    parser.add_argument("--overwrite", action="store_true", help="覆盖已有课程")
    parser.add_argument("--min-questions", type=int, default=30, help="题量下限（子树汇总）")
    args = parser.parse_args()

    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        counts = subtree_question_counts(db)
        points = (
            db.execute(
                select(KnowledgePoint)
                .where(KnowledgePoint.level == 3)
                .order_by(KnowledgePoint.sort_order, KnowledgePoint.id)
            )
            .scalars()
            .all()
        )

        generated = 0
        skipped = 0
        no_question = 0
        for point in points:
            count = counts.get(point.id, 0)
            if count < args.min_questions:
                continue
            lesson, created = generate_lesson(db, point, overwrite=args.overwrite)
            if not created:
                skipped += 1
                continue
            if not (lesson.example_ids or lesson.variant_ids):
                no_question += 1
            generated += 1
        db.commit()

        total = db.execute(select(KnowledgePoint).where(KnowledgePoint.level == 3)).scalars().all()
        eligible = sum(1 for point in total if counts.get(point.id, 0) >= args.min_questions)
        print(
            f"生成 {generated} 个课程，跳过 {skipped} 个已有课程"
            f"（题量 ≥ {args.min_questions} 的考点共 {eligible} 个，无例题 {no_question} 个，"
            f"第三级考点共 {len(total)} 个）"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
