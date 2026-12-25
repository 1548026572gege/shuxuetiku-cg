from collections import defaultdict

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.associations import question_kp
from app.models.knowledge import KnowledgePoint


def get_descendant_ids(db: Session, kp_id: int) -> list[int]:
    """返回考点自身及全部后代 ID（模块/章节筛选时联动下级）。"""
    rows = db.execute(select(KnowledgePoint.id, KnowledgePoint.parent_id)).all()
    children: dict[int | None, list[int]] = defaultdict(list)
    for node_id, parent_id in rows:
        children[parent_id].append(node_id)

    result: list[int] = []
    stack = [kp_id]
    while stack:
        current = stack.pop()
        result.append(current)
        stack.extend(children.get(current, []))
    return result


def direct_question_counts(db: Session) -> dict[int, int]:
    rows = db.execute(
        select(question_kp.c.knowledge_point_id, func.count(question_kp.c.question_id)).group_by(
            question_kp.c.knowledge_point_id
        )
    ).all()
    return {kp_id: count for kp_id, count in rows}


def build_knowledge_tree(db: Session) -> list[dict]:
    """构建 模块—章节—考点—题型 四级树，并自底向上汇总题目数量。"""
    nodes = db.execute(
        select(KnowledgePoint).order_by(KnowledgePoint.level, KnowledgePoint.sort_order, KnowledgePoint.id)
    ).scalars().all()
    direct = direct_question_counts(db)

    tree: dict[int, dict] = {}
    for node in nodes:
        tree[node.id] = {
            "id": node.id,
            "name": node.name,
            "code": node.code,
            "parent_id": node.parent_id,
            "level": node.level,
            "sort_order": node.sort_order,
            "exam_frequency": node.exam_frequency,
            "literacy": node.literacy,
            "difficulty_range": node.difficulty_range,
            "score_range": node.score_range,
            "exam_trend": node.exam_trend,
            "description": node.description,
            "question_count": direct.get(node.id, 0),
            "children": [],
        }

    roots: list[dict] = []
    for node in sorted(nodes, key=lambda n: n.level, reverse=True):
        item = tree[node.id]
        if node.parent_id and node.parent_id in tree:
            tree[node.parent_id]["children"].append(item)

    for node in sorted(nodes, key=lambda n: n.level, reverse=True):
        if node.parent_id and node.parent_id in tree:
            tree[node.parent_id]["question_count"] += tree[node.id]["question_count"]
        else:
            roots.append(tree[node.id])

    def sort_children(items: list[dict]) -> None:
        items.sort(key=lambda x: (x["sort_order"], x["id"]))
        for child in items:
            sort_children(child["children"])

    roots.sort(key=lambda x: (x["sort_order"], x["id"]))
    for root in roots:
        sort_children(root["children"])
    return roots


def find_node_path(db: Session, kp_id: int) -> list[KnowledgePoint]:
    path: list[KnowledgePoint] = []
    current = db.get(KnowledgePoint, kp_id)
    while current is not None:
        path.append(current)
        current = db.get(KnowledgePoint, current.parent_id) if current.parent_id else None
    return list(reversed(path))
