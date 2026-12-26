"""在线批量导入：批次与草稿条目。

页面上传的 LaTeX 文本先解析成草稿条目（不入题库），教师确认后再写入 `question`；
批次保留下来便于回看历史与分批确认。
"""

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base
from app.models.learning import User


class ImportBatch(Base):
    __tablename__ = "import_batch"

    id: Mapped[int] = mapped_column(primary_key=True)
    filename: Mapped[str] = mapped_column(String(255), default="pasted.tex")
    # 创建者：账号注销后批次保留，创建人置空
    created_by: Mapped[int | None] = mapped_column(ForeignKey("user.id", ondelete="SET NULL"))
    # draft（草稿）/ committed（已确认）
    status: Mapped[str] = mapped_column(String(16), default="draft")
    total: Mapped[int] = mapped_column(Integer, default=0)
    parsed: Mapped[int] = mapped_column(Integer, default=0)
    failed: Mapped[int] = mapped_column(Integer, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime, server_default=func.now())

    creator: Mapped[User | None] = relationship()
    items: Mapped[list[ImportItem]] = relationship(
        back_populates="batch", cascade="all, delete-orphan"
    )


class ImportItem(Base):
    __tablename__ = "import_item"

    id: Mapped[int] = mapped_column(primary_key=True)
    batch_id: Mapped[int] = mapped_column(
        ForeignKey("import_batch.id", ondelete="CASCADE"), index=True
    )
    # 解析出的题目草稿：题干、选项、答案、解析、年份、试卷、题型等
    payload: Mapped[dict[str, Any] | None] = mapped_column(JSON)
    # pending（待确认）/ imported（已入库）/ skipped（题号冲突跳过）/ error（解析或入库失败）
    status: Mapped[str] = mapped_column(String(16), default="pending")
    message: Mapped[str | None] = mapped_column(String(255))
    # 入库成功后的题目 id（题目被删除后仅作留痕，不做外键约束）
    question_id: Mapped[int | None] = mapped_column(Integer)

    batch: Mapped[ImportBatch] = relationship(back_populates="items")
