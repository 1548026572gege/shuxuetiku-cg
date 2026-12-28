"""清除 AI 代理体验测试遗留的 4 道导入题。

体验测试用 `ai_agent_import.tex` 验证导入与回滚，留下 4 道题干 12—21 字的
测试题（`IMPORT-1-01` ~ `IMPORT-4-01`，卷别「测试代理导入验证卷」/
「ai_agent_probe」）。它们 origin 记为真题、status 为已发布，会出现在题库
列表、全文检索与推荐里，故按「彻底删除」处理：先清关联表，再删题目，最后
删空的导入批次。

删除前会把题目与关联记录打印出来（含 id、题号、卷别、题干摘要），便于事后
追溯；完整业务库未备份时请先执行 `python scripts/backup_db.py`。

删完须重建 FTS 索引：`python scripts/build_fts.py --apply`（或在服务中触发）。

用法：
    python scripts/purge_ai_test_imports.py            # 预览
    python scripts/purge_ai_test_imports.py --apply    # 删除
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import bindparam, inspect, select, text  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.db.base import SessionLocal  # noqa: E402
from app.models.question import Question  # noqa: E402

TEST_PAPERS = ("测试代理导入验证卷", "ai_agent_probe")
# 可能通过 question_id 引用题目的表，按实际列名探测后清理
REFERENCE_TABLES = (
    "content_audit",
    "favorite",
    "import_item",
    "paper_item",
    "question_figure",
    "question_kp",
    "question_relation",
    "question_tag",
    "question_version",
    "user_answer",
    "wrong_question",
    "knowledge_state",
    "knowledge_snapshot",
)


def _delete(db, table: str, ids: list[int]) -> None:
    db.execute(
        text(f"delete from {table} where question_id in :ids").bindparams(
            bindparam("ids", expanding=True)
        ),
        {"ids": ids},
    )


def _count(db, table: str, ids: list[int]) -> int:
    return db.execute(
        text(f"select count(*) from {table} where question_id in :ids").bindparams(
            bindparam("ids", expanding=True)
        ),
        {"ids": ids},
    ).scalar() or 0


def main() -> int:
    parser = argparse.ArgumentParser(description="删除 AI 测试遗留的导入题")
    parser.add_argument("--apply", action="store_true", help="执行删除")
    args = parser.parse_args()

    with SessionLocal() as db:
        questions = db.scalars(
            select(Question).where(
                (Question.code.like("IMPORT-%")) | (Question.paper.in_(TEST_PAPERS))
            )
        ).all()
        if not questions:
            print("没有匹配的测试导入题，无需处理")
            return 0

        ids = [question.id for question in questions]
        print(f"匹配 {len(ids)} 道：{ids}")
        for question in questions:
            print(
                f"  [{question.id}] {question.code} 卷别={question.paper!r} "
                f"题干={(question.stem or '')[:40]!r}"
            )

        inspector = inspect(db.get_bind())
        references = {}
        for table in REFERENCE_TABLES:
            if not inspector.has_table(table):
                continue
            columns = {column["name"] for column in inspector.get_columns(table)}
            if "question_id" in columns:
                count = _count(db, table, ids)
                if count:
                    references[table] = count
        print("关联记录：" + (", ".join(f"{k} {v} 条" for k, v in references.items()) or "无"))

        batches = db.execute(
            text(
                "select id, filename from import_batch "
                "where id in (select batch_id from import_item where question_id in :ids)"
            ).bindparams(bindparam("ids", expanding=True)),
            {"ids": ids},
        ).all()
        print(f"涉及导入批次：{[tuple(row) for row in batches] or '无'}")

        if not args.apply:
            print("\n预览完成（加 --apply 执行删除，之后需重建 FTS 索引）")
            return 0

        for table in references:
            _delete(db, table, ids)
        db.execute(
            text("delete from question where id in :ids").bindparams(
                bindparam("ids", expanding=True)
            ),
            {"ids": ids},
        )
        for batch_id, name in [(row[0], row[1]) for row in batches]:
            remaining = db.execute(
                text("select count(*) from import_item where batch_id = :bid"), {"bid": batch_id}
            ).scalar()
            if not remaining:
                db.execute(text("delete from import_batch where id = :bid"), {"bid": batch_id})
                print(f"已删除空导入批次 #{batch_id}（{name}）")
        db.commit()
        print(f"已删除 {len(ids)} 道测试题及 {sum(references.values())} 条关联记录")
        print("请重建全文索引：python scripts/build_fts.py --apply")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
