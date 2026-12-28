"""知识体系与演示账号种子数据。

题目内容由导入管线（`scripts/import_questions.py` 等）灌入，本模块只负责两件事：
按新课标建四级知识树、建一个演示学生账号与示例学习计划。
知识树已存在即视为初始化完成，可重复调用。
"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.knowledge import KnowledgePoint
from app.models.learning import StudyPlan, User

from app.db.knowledge_tree import KP_TREE  # noqa: E402


def _create_knowledge(db: Session) -> dict[str, KnowledgePoint]:
    kp_map: dict[str, KnowledgePoint] = {}
    for module_index, module in enumerate(KP_TREE, start=1):
        module_node = KnowledgePoint(
            name=module["name"], code=f"M{module_index:02d}", level=1, sort_order=module_index
        )
        db.add(module_node)
        db.flush()
        kp_map[module["name"]] = module_node

        for chapter_index, chapter in enumerate(module["children"], start=1):
            chapter_node = KnowledgePoint(
                name=chapter["name"],
                code=f"M{module_index:02d}-C{chapter_index:02d}",
                level=2,
                parent_id=module_node.id,
                sort_order=chapter_index,
                exam_trend=chapter.get("trend"),
            )
            db.add(chapter_node)
            db.flush()
            kp_map[chapter["name"]] = chapter_node

            for point_index, point in enumerate(chapter["children"], start=1):
                point_node = KnowledgePoint(
                    name=point["name"],
                    code=f"M{module_index:02d}-C{chapter_index:02d}-P{point_index:02d}",
                    level=3,
                    parent_id=chapter_node.id,
                    sort_order=point_index,
                    exam_frequency=point.get("frequency"),
                    literacy=point.get("literacy"),
                    difficulty_range=point.get("difficulty_range"),
                    score_range=point.get("score_range"),
                )
                db.add(point_node)
                db.flush()
                kp_map[point["name"]] = point_node

                for topic_index, topic_name in enumerate(point.get("children", []), start=1):
                    topic_node = KnowledgePoint(
                        name=topic_name,
                        code=f"M{module_index:02d}-C{chapter_index:02d}-P{point_index:02d}-T{topic_index:02d}",
                        level=4,
                        parent_id=point_node.id,
                        sort_order=topic_index,
                        exam_frequency=point.get("frequency"),
                        difficulty_range=point.get("difficulty_range"),
                    )
                    db.add(topic_node)
                    db.flush()
                    kp_map[topic_name] = topic_node
    return kp_map


def seed(db: Session) -> None:
    # 知识树已存在即视为初始化完成，避免重复调用时重复建树
    if db.execute(select(KnowledgePoint.id).limit(1)).first() is not None:
        return

    user = db.execute(select(User).where(User.id == 1)).scalars().first()
    if user is None:
        user = User(id=1, username="demo", nickname="演示学生", role="student", target_score=120)
        db.add(user)
        db.flush()

    _create_knowledge(db)

    db.add(
        StudyPlan(
            user_id=user.id,
            title="一轮通关：集合与函数基础",
            stage="一轮",
            target_score=120,
            daily_goal=15,
            progress=35,
        )
    )

    db.commit()
