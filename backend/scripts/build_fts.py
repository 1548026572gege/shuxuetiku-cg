"""重建题目全文检索索引（SQLite FTS5）。

索引内容是「英文/数字词 + 中文二元组」的 token 流，覆盖题号、题干、选项、答案、解析、
主考点与标签。新增/修改题目后需重跑本脚本（全量重建约几十秒）。

用法：python scripts/build_fts.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select, text  # noqa: E402
from sqlalchemy.orm import selectinload  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.db.base import SessionLocal  # noqa: E402
from app.models.question import Question  # noqa: E402
from app.services.text_search import index_text  # noqa: E402

BATCH = 1000


def main() -> int:
    started = time.time()
    with SessionLocal() as db:
        db.execute(text("DROP TABLE IF EXISTS question_fts"))
        db.execute(text("CREATE VIRTUAL TABLE question_fts USING fts5(question_id UNINDEXED, text)"))

        questions = db.execute(
            select(Question).options(
                selectinload(Question.primary_kp), selectinload(Question.tags)
            )
        ).scalars().all()

        batch: list[dict] = []
        for question in questions:
            tokens = index_text(
                question.code,
                question.stem,
                str(question.options or ""),
                question.answer,
                question.analysis,
                question.primary_kp.name if question.primary_kp else None,
                " ".join(tag.name for tag in question.tags),
            )
            batch.append({"question_id": question.id, "text": tokens})
            if len(batch) >= BATCH:
                db.execute(
                    text("INSERT INTO question_fts (question_id, text) VALUES (:question_id, :text)"), batch
                )
                batch.clear()
        if batch:
            db.execute(text("INSERT INTO question_fts (question_id, text) VALUES (:question_id, :text)"), batch)
        db.commit()

    print(f"索引完成：{len(questions)} 道题，用时 {time.time() - started:.1f}s")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
