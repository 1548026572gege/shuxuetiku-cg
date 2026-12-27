"""专题课程相关数据结构：列表摘要、课程详情与保存入参。"""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import Field

from app.schemas.common import ORMModel
from app.schemas.question import QuestionBrief


class LessonSection(ORMModel):
    """分节讲解的一节：标题 + 正文（正文支持 $...$ 公式）。"""

    title: str
    content: str


class LessonSummary(ORMModel):
    """课程列表项：考点定位信息 + 是否已建课程。"""

    kp_id: int
    kp_name: str
    module_name: str | None = None
    chapter_name: str | None = None
    question_count: int = 0
    exam_frequency: str | None = None
    has_lesson: bool = False
    updated_at: datetime | None = None


class LessonGroup(ORMModel):
    """按模块分组的课程列表。"""

    module_id: int
    module_name: str
    items: list[LessonSummary] = []


class LessonQuestion(QuestionBrief):
    """课程里的例题/变式：在题目摘要上补答案、解析与配图。"""

    answer: str
    analysis: str | None = None
    figure_urls: list[str] = []


class RelatedKP(ORMModel):
    """同章其他考点入口。"""

    kp_id: int
    kp_name: str
    question_count: int = 0
    has_lesson: bool = False


class LessonDetail(ORMModel):
    kp_id: int
    kp_name: str
    module_name: str | None = None
    chapter_name: str | None = None
    exam_frequency: str | None = None
    # 该考点子树的题量
    practice_count: int = 0
    objectives: str | None = None
    intro: str | None = None
    sections: list[LessonSection] = []
    summary: str | None = None
    status: str = "published"
    updated_at: datetime | None = None
    examples: list[LessonQuestion] = []
    variants: list[LessonQuestion] = []
    related_kps: list[RelatedKP] = []


class LessonSaveOut(LessonDetail):
    """保存结果：课程详情 + 被剔除的不存在题号。"""

    skipped_ids: list[int] = []


class LessonUpdateIn(ORMModel):
    """课程保存入参：只更新显式传入的字段。"""

    objectives: str | None = None
    intro: str | None = None
    sections: list[LessonSection] | None = None
    example_ids: list[int] | None = Field(default=None, max_length=4)
    variant_ids: list[int] | None = Field(default=None, max_length=4)
    summary: str | None = None
    status: Literal["draft", "published"] | None = None
