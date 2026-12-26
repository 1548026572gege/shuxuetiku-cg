from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class AuditCreate(BaseModel):
    output: str = Field(min_length=1, description="待审内容（解析文本，公式用 $...$）")
    source: str = Field(default="manual", pattern="^(manual|ai)$")
    model: str | None = None
    prompt_hash: str | None = None


class AuditReview(BaseModel):
    approve: bool
    note: str | None = None
    # 通过时是否把内容写入题目
    apply: bool = True
    # 写入目标字段
    target: str = Field(default="analysis", pattern="^(analysis|board_content|tips|pitfalls|summary)$")


class AuditOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    question_id: int
    source: str
    model: str | None
    status: str
    output: str
    review_note: str | None
    reviewer_name: str | None = None
    created_at: datetime
    reviewed_at: datetime | None


class AuditQueueItem(BaseModel):
    """教师工作台待审队列的单条记录：题号与题干摘要用于识别，输出截断用于快速判断。"""

    id: int
    question_id: int
    question_code: str
    stem: str
    source: str
    model: str | None
    output: str
    created_at: datetime
    reviewer_name: str | None = None


class AuditQueuePage(BaseModel):
    """待审队列分页，结构与项目其它列表接口一致。"""

    items: list[AuditQueueItem]
    total: int
    page: int
    page_size: int


class VersionCreate(BaseModel):
    note: str | None = Field(default=None, max_length=128)


class VersionOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    question_id: int
    version_no: int
    change_note: str | None
    editor_name: str | None = None
    created_at: datetime
    snapshot: dict
