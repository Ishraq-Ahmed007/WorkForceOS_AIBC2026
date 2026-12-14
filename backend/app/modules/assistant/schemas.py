"""Pydantic schemas for tools, action cards and the run log.

Card payloads are validated by kind: a card's JSON is never trusted without
this check, both when it is proposed and again just before it is applied.
"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.core import permissions as P


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ReadTaskIn(StrictModel):
    task_id: int


class TaskSnapshotOut(StrictModel):
    id: int
    title: str
    status: str
    required_skills: list[str]
    estimated_hours: float


class CapacityIn(StrictModel):
    employee_id: int
    extra_hours: float = Field(default=0, ge=0, le=200)


class CapacityOut(StrictModel):
    employee_id: int
    name: str
    availability: float
    weekly_capacity_hours: int
    open_hours: float
    free_hours: float
    within_capacity: bool


class ProposeAssignmentIn(StrictModel):
    """The workspace is taken from the login context, never from these arguments."""

    run_id: int
    task_id: int
    employee_id: int
    reason: Optional[str] = Field(default=None, max_length=1000)
    idempotency_key: str = Field(min_length=3, max_length=100)
    summary: str = Field(min_length=3, max_length=500)
    citations: list[str] = Field(default_factory=list)


class ProposeAssignmentOut(StrictModel):
    card_id: int
    status: str
    summary: str
    expires_at: datetime


class ApplyCardIn(StrictModel):
    card_id: int


class ApplyCardOut(StrictModel):
    card_id: int
    status: str
    changed: bool
    message: str


class TaskAssignPayload(StrictModel):
    task_id: int
    employee_id: int
    reason: Optional[str] = Field(default=None, max_length=1000)


CARD_PAYLOADS: dict[str, type[BaseModel]] = {"task.assign": TaskAssignPayload}

# A card can only be confirmed and applied by someone who already holds this permission.
CARD_PERMISSIONS: dict[str, str] = {"task.assign": P.PROJECTS_MANAGE}
CARD_KINDS = tuple(CARD_PAYLOADS)

TOOL_KINDS = ("read", "compute", "propose", "commit")


class CardOut(BaseModel):
    id: int
    kind: str
    payload: dict
    summary: str
    citations: list[str]
    status: str
    proposed_by: str
    run_id: Optional[int]
    requires_permission: str
    created_at: datetime
    expires_at: datetime
    confirmed_by_user_id: Optional[int]
    confirmed_at: Optional[datetime]
    applied_by_user_id: Optional[int]
    applied_at: Optional[datetime]
    failure_reason: Optional[str]
    rejected_reason: Optional[str]
    used_rules_fallback: bool
    fallback_reason: Optional[str]


class RejectBody(StrictModel):
    reason: str = Field(min_length=3, max_length=1000)


class RunStepOut(BaseModel):
    id: int
    step_no: int
    tool: str
    kind: str
    input: dict
    output: dict
    duration_ms: int
    created_at: datetime


class RunOut(BaseModel):
    id: int
    trigger: str
    playbook: Optional[str]
    status: str
    model: Optional[str]
    fallback_reason: Optional[str]
    step_count: int
    card_ids: list[int]
    created_at: datetime
    finished_at: Optional[datetime]
    steps: list[RunStepOut]
