"""把 knowledge_tree.TOPICS 里的题型（第四级）同步进数据库，幂等、不动已有题目关联。

用法：
    python scripts/sync_topics.py
"""

from __future__ import annotations

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND_DIR))

from sqlalchemy import select  # noqa: E402

import app.models  # noqa: E402,F401
import app.models.associations  # noqa: E402,F401
from app.db.base import Base, SessionLocal, engine  # noqa: E402
from app.db.knowledge_tree import TOPICS  # noqa: E402
from app.models.knowledge import KnowledgePoint  # noqa: E402


def main() -> int:
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        nodes = db.scalars(select(KnowledgePoint)).all()
        by_parent: dict[int, set[str]] = {}
        for node in nodes:
            if node.parent_id:
                by_parent.setdefault(node.parent_id, set()).add(node.name)
        by_name: dict[str, KnowledgePoint] = {node.name: node for node in nodes}
        max_sort: dict[int, int] = {}
        for node in nodes:
            if node.parent_id:
                max_sort[node.parent_id] = max(max_sort.get(node.parent_id, 0), node.sort_order)

        added = 0
        skipped = 0
        for point_name, topics in TOPICS.items():
            point = by_name.get(point_name)
            if point is None:
                print(f"[跳过] 未找到考点：{point_name}")
                skipped += 1
                continue
            existing = by_parent.get(point.id, set())
            for index, topic_name in enumerate(topics, start=1):
                if topic_name in existing:
                    continue
                max_sort[point.id] = max_sort.get(point.id, 0) + 1
                code = f"{point.code}-T{max_sort[point.id]:02d}"
                db.add(
                    KnowledgePoint(
                        name=topic_name,
                        code=code,
                        level=4,
                        parent_id=point.id,
                        sort_order=max_sort[point.id],
                        exam_frequency=point.exam_frequency,
                        difficulty_range=point.difficulty_range,
                    )
                )
                existing.add(topic_name)
                added += 1
        db.commit()

        levels: dict[int, int] = {}
        for node in db.scalars(select(KnowledgePoint)).all():
            levels[node.level] = levels.get(node.level, 0) + 1
        print(f"新增题型 {added} 个，跳过考点 {skipped} 个")
        print("各级节点数：", dict(sorted(levels.items())))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
