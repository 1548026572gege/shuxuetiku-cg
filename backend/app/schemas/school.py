"""校本题库：建校、邀请码加入、学校详情、统计与主库导入的数据结构。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field

from app.schemas.common import Page
from app.schemas.question import QuestionBrief


class SchoolCreateIn(BaseModel):
    """创建学校：名称必填。"""

    name: str = Field(min_length=1, max_length=64)


class JoinIn(BaseModel):
    """凭邀请码加入学校。"""

    invite_code: str = Field(min_length=1, max_length=8)


class SchoolMemberOut(BaseModel):
    """学校成员（管理员/成员）。"""

    user_id: int
    name: str
    role: str
    joined_at: datetime


class SchoolOut(BaseModel):
    """学校摘要：角色按当前用户身份给出，邀请码供成员转给同事。"""

    id: int
    name: str
    # 当前用户在该校的角色：owner（管理员）/ member（成员）
    role: str
    owner_name: str | None = None
    member_count: int
    question_count: int
    invite_code: str | None = None
    created_at: datetime


class SchoolTypeBucket(BaseModel):
    """按题型统计的校本题数。"""

    question_type: int
    label: str
    count: int


class SchoolDifficultyBucket(BaseModel):
    """按难度统计的校本题数。"""

    difficulty: int
    label: str
    count: int


class SchoolImportRecord(BaseModel):
    """最近导入的一条校本题：题号 + 题干摘要。"""

    question_id: int
    code: str
    # 题干摘要，由后端截断
    stem: str
    created_at: datetime


class SchoolDetailOut(SchoolOut):
    members: list[SchoolMemberOut] = []
    type_dist: list[SchoolTypeBucket] = []
    difficulty_dist: list[SchoolDifficultyBucket] = []
    recent_imports: list[SchoolImportRecord] = []


class SchoolImportIn(BaseModel):
    """从公共题库导入：一次最多 100 道。"""

    question_ids: list[int] = Field(min_length=1, max_length=100)


class SchoolImportSkipped(BaseModel):
    """被跳过的一道来源题及原因。"""

    question_id: int
    reason: str


class SchoolImportOut(BaseModel):
    """导入结果：新题 id 与跳过明细。"""

    imported: int
    skipped: int
    ids: list[int] = []
    skipped_reasons: list[SchoolImportSkipped] = []


class SchoolQuestionPage(Page[QuestionBrief]):
    """本校题目分页（复用题目摘要结构）。"""
