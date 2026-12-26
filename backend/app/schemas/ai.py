from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class AiProviderOut(BaseModel):
    """一家模型商的接入参数与引导信息。"""

    key: str
    name: str
    base_url: str
    model: str
    apply_url: str
    docs_url: str
    steps: list[str]


class AiSettingIn(BaseModel):
    provider: str = Field(default="deepseek", description="deepseek / qwen / kimi / custom")
    # 传空字符串表示沿用已保存的 Key
    api_key: str = Field(default="", max_length=512)
    model: str = Field(default="", max_length=64)
    base_url: str = Field(default="", max_length=255)
    enabled: bool = True


class AiSettingOut(BaseModel):
    provider: str
    model: str
    base_url: str
    # 掩码后的 Key，形如 sk-a****x9f2
    api_key: str
    enabled: bool
    updated_at: datetime | None = None


class AiGradeIn(BaseModel):
    question_id: int
    answer: str = Field(default="", description="学生作答文本")
    max_score: float | None = None


class AiGradeOut(BaseModel):
    score: float | None
    max_score: float
    points: list[str]
    mistakes: list[str]
    suggestion: str
    analysis: str
