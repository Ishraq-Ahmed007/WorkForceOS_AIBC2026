from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.tasks.service import ArtifactOut, ReviewOut


def _clean(v: str, minimum: int, field: str) -> str:
    v = " ".join(v.split()) if field == "title" else v.strip()
    if len(v) < minimum:
        raise ValueError(f"{field} must be at least {minimum} characters")
    return v


class ProjectCreate(BaseModel):
    # extra="forbid": a client can't sneak in org_id, status, etc.
    model_config = ConfigDict(extra="forbid")

    title: str = Field(max_length=200)
    description: str = Field(default="", max_length=5000)
    deadline: Optional[date] = None

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        return _clean(v, 2, "title")

    @field_validator("description")
    @classmethod
    def _description(cls, v: str) -> str:
        return v.strip()


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    title: str = Field(max_length=200)
    description: str = Field(default="", max_length=5000)
    required_skills: list[str] = Field(default_factory=list, max_length=10)
    estimated_hours: float = Field(default=4.0, gt=0, le=500)
    priority: Literal["low", "medium", "high"] = "medium"
    due_date: Optional[date] = None  # defaults to the project's deadline

    @field_validator("title")
    @classmethod
    def _title(cls, v: str) -> str:
        return _clean(v, 2, "title")

    @field_validator("description")
    @classmethod
    def _description(cls, v: str) -> str:
        return v.strip()


class ProjectTaskOut(BaseModel):
    id: int
    title: str
    description: str
    required_skills: list[str]
    estimated_hours: float
    priority: str
    status: str
    due_date: Optional[datetime]
    assignee_type: Optional[str]
    assignee_id: Optional[int]
    assignee_name: Optional[str]
    rework_count: int = 0
    completed_at: Optional[datetime] = None
    artifacts: list[ArtifactOut] = []  # saved documents, newest first
    reviews: list[ReviewOut] = []  # reviews, newest first (details private, see ReviewOut)
    lesson_id: Optional[int] = None  # the organizational lesson created from this accepted task
    lesson_archived: bool = False


class ProjectSummary(BaseModel):
    id: int
    title: str
    status: str  # active | completed
    created_at: datetime
    deadline: Optional[datetime]
    task_count: int
    open_task_count: int
    unassigned_task_count: int


class ProjectDetail(ProjectSummary):
    description: str
    tasks: list[ProjectTaskOut]
