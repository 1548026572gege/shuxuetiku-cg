"""空库初始化回归测试：`seed()` 在全新数据库上必须能跑通且可重复调用。

背景：题目数据从 `seed.py` 拆到导入管线后，`seed()` 仍引用已删除的 `QUESTIONS` /
`RELATIONS`，全新环境启动会抛 `NameError`；而既有测试在已灌数据的库上跑，且应用
以 `APP_SEED_ON_STARTUP=false` 启动，永远覆盖不到这条路径。
"""

from __future__ import annotations

from pathlib import Path

from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session

from app.db.base import Base
from app.db.seed import seed
from app.models.knowledge import KnowledgePoint
from app.models.learning import StudyPlan, User
from app.models.question import Question

# seed 建出的四级树节点数：12 模块 / 35 章 / 133 考点 / 75 题型 = 255。
# 第 76 个题型由 `scripts/sync_topics.py` 按 `knowledge_tree.TOPICS` 补齐，故灌数后口径为 256。
EXPECTED_NODES = 255


def _count(session: Session, model) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def test_seed_on_empty_database(tmp_path: Path) -> None:
    """全新库跑 seed()：不抛异常，建出四级知识树与演示账号，且不灌题目。"""
    engine = create_engine(f"sqlite:///{(tmp_path / 'empty.db').as_posix()}")
    Base.metadata.create_all(engine)

    with Session(engine) as session:
        seed(session)
        assert _count(session, KnowledgePoint) == EXPECTED_NODES
        assert _count(session, Question) == 0
        assert session.scalar(select(User).where(User.username == "demo")) is not None
        assert _count(session, StudyPlan) == 1

        # 再调一次应直接返回，不重复建树、不重复加计划
        seed(session)
        assert _count(session, KnowledgePoint) == EXPECTED_NODES
        assert _count(session, StudyPlan) == 1
