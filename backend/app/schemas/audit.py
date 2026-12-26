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
