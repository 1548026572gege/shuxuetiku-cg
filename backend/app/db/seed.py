"""知识体系与示例题目种子数据（框架演示用，正式内容需按审核流程录入）。"""

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.knowledge import KnowledgePoint
from app.models.learning import Favorite, StudyPlan, User, UserAnswer, WrongQuestion
from app.models.paper import Paper, PaperItem
from app.models.question import Question, QuestionRelation, Tag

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


def _get_or_create_tag(db: Session, name: str) -> Tag:
    tag = db.execute(select(Tag).where(Tag.name == name)).scalars().first()
    if tag is None:
        tag = Tag(name=name)
        db.add(tag)
        db.flush()
    return tag


def seed(db: Session) -> None:
    if db.execute(select(Question.id).limit(1)).first() is not None:
        return

    user = db.execute(select(User).where(User.id == 1)).scalars().first()
    if user is None:
        user = User(id=1, username="demo", nickname="演示学生", role="student", target_score=120)
        db.add(user)
        db.flush()

    kp_map = _create_knowledge(db)
    question_map: dict[str, Question] = {}

    for item in QUESTIONS:
        kp = kp_map.get(item["kp"])
        question = Question(
            code=item["code"],
            origin=item["origin"],
            stem=item["stem"],
            options=item.get("options"),
            answer=item["answer"],
            analysis=item.get("analysis"),
            board_content=item.get("board_content"),
            tips=item.get("tips"),
            summary=item.get("summary"),
            pitfalls=item.get("pitfalls"),
            question_type=item["question_type"],
            difficulty=item["difficulty"],
            year=item.get("year"),
            paper=item.get("paper"),
            region=item.get("region"),
            source=item.get("source"),
            stage=item.get("stage"),
            score=item.get("score"),
            duration=item.get("duration"),
            status=2,
            primary_kp_id=kp.id if kp else None,
        )
        db.add(question)
        if kp is not None:
            question.knowledge_points.append(kp)
        for tag_name in item.get("tags", []):
            question.tags.append(_get_or_create_tag(db, tag_name))
        db.flush()
        question_map[question.code] = question

    for relation in RELATIONS:
        source = question_map.get(relation["from"])
        target = question_map.get(relation["to"])
        if source is None or target is None:
            continue
        db.add(
            QuestionRelation(
                from_question_id=source.id,
                to_question_id=target.id,
                relation_type=relation["type"],
                change_point=relation["change"],
            )
        )

    # 演示组卷结果：真题 4 题，满分 20 分
    demo_paper = Paper(
        title="一轮复习 · 集合与复数基础卷",
        subtitle="自动组卷示例：单选 4 题，建议用时 20 分钟",
        stage="一轮",
        duration=20,
        created_by=user.id,
    )
    for index, code in enumerate(
        ("2022-新高考Ⅰ卷-01", "2023-新课标Ⅰ卷-01", "2021-新高考Ⅰ卷-01", "2022-新高考Ⅰ卷-02"),
        start=1,
    ):
        question = question_map.get(code)
        if question is None:
            continue
        demo_paper.items.append(
            PaperItem(
                question_id=question.id,
                question_type=question.question_type,
                section_order=1,
                order_no=index,
                score=5,
            )
        )
    if demo_paper.items:
        demo_paper.question_count = len(demo_paper.items)
        demo_paper.total_score = 5 * len(demo_paper.items)
        db.add(demo_paper)

    # 演示学习数据：错题、收藏、作答记录、学习计划
    demo_wrong = [
        ("2023-新课标Ⅰ卷-02", "计算失误", 0),
        ("2021-新高考Ⅰ卷-13", "知识漏洞", 1),
        ("母题-数列-02", "方法缺失", 0),
    ]
    for code, reason, mastery in demo_wrong:
        question = question_map.get(code)
        if question is None:
            continue
        db.add(WrongQuestion(user_id=user.id, question_id=question.id, reason=reason, mastery=mastery))

    for code in ("母题-函数-01", "母题-导数-01"):
        question = question_map.get(code)
        if question is None:
            continue
        db.add(Favorite(user_id=user.id, question_id=question.id, note="方法值得反复看"))

    demo_answers = [
        ("2022-新高考Ⅰ卷-01", "D", True, 70),
        ("2023-新课标Ⅰ卷-02", "B", False, 130),
        ("2020-全国Ⅰ卷-理-01", "D", True, 85),
    ]
    for code, answer, correct, duration in demo_answers:
        question = question_map.get(code)
        if question is None:
            continue
        db.add(
            UserAnswer(
                user_id=user.id,
                question_id=question.id,
                answer=answer,
                is_correct=correct,
                duration=duration,
            )
        )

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
