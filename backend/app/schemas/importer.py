"""在线批量导入：解析入参、草稿条目、批次与确认结果的数据结构。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ImportIn(BaseModel):
    """上传内容：文件名为展示用（可省略），正文为 LaTeX 文本。"""

    filename: str = Field(default="pasted.tex", max_length=255)
    content: str


class ImportItemOut(BaseModel):
    """一条草稿条目：题干只回摘要，完整内容留在 payload 里。"""

    id: int
    code: str | None = None
    # 题干摘要（后端截断到 80 字）
    stem: str
    question_type: int
    has_answer: bool
    has_analysis: bool
    status: str
    message: str | None = None
    question_id: int | None = None


class ImportBatchOut(BaseModel):
    """批次摘要：解析成功/失败与入库进度。"""

    id: int
    filename: str
    status: str
    total: int
    parsed: int
    failed: int
    imported: int
    skipped: int
    created_at: datetime


class ImportBatchDetailOut(ImportBatchOut):
    """批次详情：附带分页草稿条目。"""

    items: list[ImportItemOut] = []
    item_total: int = 0
    page: int = 1
    page_size: int = 20


class ImportCommitResult(BaseModel):
    """确认入库结果：成功、跳过（题号冲突）与失败明细。"""

    imported: int
    skipped: int
    errors: list[str] = []
