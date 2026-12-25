from sqlalchemy import Column, ForeignKey, Table

from app.db.base import Base

# 题目 — 考点（多对多），题目主考点由 question.primary_kp_id 记录
question_kp = Table(
    "question_kp",
    Base.metadata,
    Column("question_id", ForeignKey("question.id", ondelete="CASCADE"), primary_key=True),
    Column("knowledge_point_id", ForeignKey("knowledge_point.id", ondelete="CASCADE"), primary_key=True),
)

# 题目 — 标签（多对多）
question_tag = Table(
    "question_tag",
    Base.metadata,
    Column("question_id", ForeignKey("question.id", ondelete="CASCADE"), primary_key=True),
    Column("tag_id", ForeignKey("tag.id", ondelete="CASCADE"), primary_key=True),
)
