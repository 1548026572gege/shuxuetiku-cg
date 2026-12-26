"""班级作业：建班、邀请码加入、布置作业与完成情况的数据结构。"""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, Field


class ClassCreateIn(BaseModel):
    """创建班级：名称必填，简介选填。"""

    name: str = Field(min_length=1, max_length=64)
    description: str | None = Field(default=None, max_length=255)


class JoinIn(BaseModel):
    """凭邀请码加入班级。"""

    invite_code: str = Field(min_length=1, max_length=8)


class ClassMemberOut(BaseModel):
    """班级成员（老师/学生）。"""

    user_id: int
    name: str
    role: str
    joined_at: datetime


class ClassOut(BaseModel):
    """班级摘要：角色与邀请码按当前用户身份给出。"""

    id: int
    name: str
    description: str | None = None
    # 当前用户在该班的角色：owner（老师）/ student（学生）
    role: str
    owner_name: str | None = None
    member_count: int
    assignment_count: int
    # 仅班级创建者可见
    invite_code: str | None = None
    created_at: datetime


class AssignmentOut(BaseModel):
    """一条作业：附带试卷信息、完成进度与我的完成状态。"""

    id: int
    class_id: int
    class_name: str
    # 自建试卷作业的试卷 id；真题卷作业为 None
    paper_id: int | None = None
    paper_title: str
    title: str
    # custom 自建试卷 / real 真题卷（在线整卷作答）
    kind: str = "custom"
    real_year: int | None = None
    real_paper: str | None = None
    question_count: int
    total_score: float
    due_at: datetime | None = None
    created_at: datetime
    done_count: int
    member_count: int
    # done（已完成）/ pending（未完成）
    my_status: str
    my_submitted_at: datetime | None = None
    # 该卷在本班成员中待批改的解答题条数（自建试卷为 0）
    pending_grading: int = 0


class ClassDetailOut(ClassOut):
    members: list[ClassMemberOut] = []
    assignments: list[AssignmentOut] = []


class AssignmentCreateIn(BaseModel):
    """布置作业：自建试卷（paper_id）与真题卷（real_year + real_paper）二选一。

    标题留空时沿用试卷标题（真题卷用「年份-卷别」）。
    """

    paper_id: int | None = None
    real_year: int | None = Field(default=None, ge=1949, le=2100)
    real_paper: str | None = Field(default=None, max_length=64)
    title: str | None = Field(default=None, max_length=128)
    due_at: datetime | None = None


class SubmissionIn(BaseModel):
    """完成标记：备注与用时（分钟）均选填。"""

    note: str | None = Field(default=None, max_length=255)
    duration: int | None = Field(default=None, ge=0, le=600)


class SubmissionOut(BaseModel):
    """一条完成记录。"""

    user_id: int | None = None
    user_name: str
    note: str | None = None
    duration: int | None = None
    submitted_at: datetime


class PendingMemberOut(BaseModel):
    """尚未完成该作业的班级成员。"""

    user_id: int
    name: str
    role: str


class AssignmentDetailOut(AssignmentOut):
    submissions: list[SubmissionOut] = []
    pending_members: list[PendingMemberOut] = []
