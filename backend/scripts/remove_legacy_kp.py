"""彻底删除知识树里的「旧大纲专题」模块（新课标已删减内容）。

背景：这个模块（1 模块 + 1 章 + 6 考点）是早年为 1952—2020 年旧大纲真题临时挂的归属，
新课标的 12 个模块里没有对应位置。现在按「删除模块、题目主考点一并置空」处理：
题目本身照常可检索、作答、组卷，只是不再计入考点掌握度与按考点推荐。

脚本做三件事（先打印、`--apply` 才写库）：
1. 删掉指向子树节点的 `question_kp` 关联；
2. 把主考点落在子树上的题目 `primary_kp_id` 置空，并给每题留一版 `question_version` 快照；
3. 按从叶到根的顺序删除 7 个知识节点。

知识树常量（`app/db/knowledge_tree.py`）已同步移除该模块，新建库不会再生成，
所以脚本在新库上运行是幂等的空操作。

用法：
    python scripts/remove_legacy_kp.py            # 预览
    python scripts/remove_legacy_kp.py --apply    # 写库
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select, text  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.db.base import SessionLocal  # noqa: E402
from app.models.knowledge import KnowledgePoint  # noqa: E402
from app.models.question import Question  # noqa: E402
from app.services.audit import add_version  # noqa: E402

# 待删除模块名，与 knowledge_tree.TREE 里已移除的条目一致
LEGACY_MODULE = "旧大纲专题"
NOTE = "删除旧大纲专题：题目主考点置空"


def _subtree(db) -> list[KnowledgePoint]:
    """按从叶到根的顺序返回模块子树，便于逐层删除。"""
    root = db.scalar(select(KnowledgePoint).where(KnowledgePoint.name == LEGACY_MODULE))
    if root is None:
        return []
    order: list[KnowledgePoint] = []
    queue = [root]
    while queue:
        node = queue.pop(0)
        order.append(node)
        queue.extend(
            db.scalars(
                select(KnowledgePoint).where(KnowledgePoint.parent_id == node.id)
            ).all()
        )
    return list(reversed(order))


def main() -> int:
    parser = argparse.ArgumentParser(description="删除旧大纲专题模块并把相关题目主考点置空")
    parser.add_argument("--apply", action="store_true", help="写入数据库")
    args = parser.parse_args()

    with SessionLocal() as db:
        nodes = _subtree(db)
        if not nodes:
            print(f"库里没有「{LEGACY_MODULE}」模块，无需处理（新建库不会再生成）")
            return 0

        ids = [node.id for node in nodes]
        marks = ",".join(str(item) for item in ids)
        print(f"待删除节点 {len(nodes)} 个（叶→根）：")
        for node in nodes:
            print(f"  [{node.id}] {node.name}（level {node.level}）")

        link_count = db.execute(
            text(f"select count(*) from question_kp where knowledge_point_id in ({marks})")
        ).scalar()
        questions = db.execute(
            text(
                f"select count(distinct question_id) from question_kp"
                f" where knowledge_point_id in ({marks})"
            )
        ).scalar()
        primary_questions = db.scalars(
            select(Question).where(Question.primary_kp_id.in_(ids)).order_by(Question.id)
        ).all()
        print(f"question_kp 关联 {link_count} 条，涉及题目 {questions} 道，"
              f"主考点落在此处 {len(primary_questions)} 道")

        if args.apply:
            db.execute(text(f"delete from question_kp where knowledge_point_id in ({marks})"))
            for question in primary_questions:
                question.primary_kp_id = None
                add_version(db, question, None, NOTE)
            for node in nodes:
                db.delete(node)
            db.flush()
            db.commit()

            left_primary = db.execute(
                text("select count(*) from question where primary_kp_id is null")
            ).scalar()
            left_nodes = db.execute(text("select count(*) from knowledge_point")).scalar()
            print(f"\n已删除 {len(nodes)} 个节点、{link_count} 条关联，"
                  f"{len(primary_questions)} 道题主考点置空")
            print(f"复核：知识节点 {left_nodes} 个，未挂主考点题 {left_primary} 道")
        else:
            print(f"\n预览：将删除 {len(nodes)} 个节点、{link_count} 条关联，"
                  f"{len(primary_questions)} 道题主考点置空（加 --apply 写库）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
