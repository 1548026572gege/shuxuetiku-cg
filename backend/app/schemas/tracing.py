from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class TracingStateItem(BaseModel):
    """单个 level3 考点的掌握状态。"""

    kp_id: int
    kp_name: str
    module_name: str | None = None
    # BKT 掌握概率 0—1（无作答时为初始值 0.3）
    prob: float
    attempts: int
    correct: int
    # 正确率 0—1，无作答时为空
    accuracy: float | None = None
    updated_at: datetime | None = None
    # 已掌握 / 较熟练 / 初步掌握 / 薄弱 / 未测
    level_label: str


class TracingModuleItem(BaseModel):
    """模块平均掌握度。"""

    module_name: str
    avg_prob: float
    kp_count: int


class TracingStateOut(BaseModel):
    items: list[TracingStateItem]
    modules: list[TracingModuleItem]


class CurvePoint(BaseModel):
    """曲线上的一个点：第几次作答与作答后的掌握概率。"""

    index: int
    date: datetime
    prob: float
    correct: bool


class CurveOut(BaseModel):
    points: list[CurvePoint]
    current: float
    attempts: int
    correct: int


__all__ = [
    "TracingStateItem",
    "TracingModuleItem",
    "TracingStateOut",
    "CurvePoint",
    "CurveOut",
]
