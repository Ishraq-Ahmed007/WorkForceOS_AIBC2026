from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.modules.evaluations.service import EvaluationOut
from app.modules.tasks.service import AgentRunOut, ArtifactOut, ReviewOut


class ProjectCreate(BaseModel):
    # extra="forbid": a client can't sneak in org_id, status, assignees, etc.
    model_config = ConfigDict(extra="forbid")

    goal_text: str = Field(min_length=10, max_length=2000)
    title: Optional[str] = Field(default=None, max_length=200)
    deadline: Optional[date] = None

    @field_validator("goal_text")
    @classmethod
    def _strip_goal(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 10:
            raise ValueError("goal_text must be at least 10 characters")
        return v


class PlanProvenance(BaseModel):
    provider: str
    mode: Literal["demo", "llm"]
    method: str  # keyword_template | llm
    label: str  # human-readable, e.g. "Demo planner: keyword/template matching (not a language model)"
    matched_keywords: list[str] = []
    attempts: int
    fallback_reason: Optional[str] = None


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
    agent_runs: list[AgentRunOut] = []  # AI-agent runs with their step log, newest first
    reviews: list[ReviewOut] = []  # manager reviews, newest first (details private, see ReviewOut)
    evaluation: Optional[EvaluationOut] = None  # only if the caller may see it
    evaluation_hidden: bool = False  # an evaluation exists but is private to managers and the assignee
    lesson_id: Optional[int] = None  # the organizational lesson created from this accepted task
    lesson_archived: bool = False


class ProjectSummary(BaseModel):
    id: int
    title: str
    status: str
    pipeline_stage: str
    created_at: datetime
    deadline: Optional[datetime]
    task_count: int
    open_task_count: int
    unassigned_task_count: int


class ProjectDetail(ProjectSummary):
    goal_text: str
    tasks: list[ProjectTaskOut]
    plan: Optional[PlanProvenance]  # None for projects not created by the planner (e.g. seeded)
    plan_summary: Optional[str]
