from __future__ import annotations

from pydantic import BaseModel, Field

from app.schemas.question import QuestionBrief


class WeakKpRef(BaseModel):
    """推荐依据里的薄弱考点：正确率按 0—1 返回，无作答时为空。"""

    id: int
    name: str
    rate: float | None = None


class RecommendItem(BaseModel):
    question: QuestionBrief
    # 推荐理由，如「薄弱考点：等差数列（正确率 33%）」
    reason: str
    kp_name: str | None = None


class RecommendBasis(BaseModel):
    # 最近 30 条作答的正确率（0—1），无作答时为空
    accuracy: float | None = None
    target_difficulty: int
    answered_recent: int
    weak_kps: list[WeakKpRef] = []


class RecommendOut(BaseModel):
    items: list[RecommendItem]
    basis: RecommendBasis


class AdaptiveIn(BaseModel):
    # 为空时使用当前最薄弱考点
    kp_id: int | None = None
    difficulty: int = Field(default=2, ge=1, le=5)
    exclude_ids: list[int] = []
    # 上一题是否答对：对则难度 +1，错则 −1
    last_correct: bool | None = None


class AdaptiveOut(BaseModel):
    # 无可用题目时 question 为 null，原因写在 message
    question: QuestionBrief | None = None
    difficulty: int
    reason: str = ""
    message: str | None = None


__all__ = [
    "WeakKpRef",
    "RecommendItem",
    "RecommendBasis",
    "RecommendOut",
    "AdaptiveIn",
    "AdaptiveOut",
]
