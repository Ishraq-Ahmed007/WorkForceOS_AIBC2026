"""Pydantic schemas for PromiseDesk. Clients never send an organization id."""
from datetime import date, datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.modules.promisedesk.changes import ChangeOut


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ClientIn(StrictModel):
    name: str = Field(min_length=2, max_length=120)
    contact_email: Optional[str] = Field(default=None, max_length=180)
    notes: str = Field(default="", max_length=2000)


class ClientOut(StrictModel):
    id: int
    name: str
    contact_email: Optional[str]
    notes: str
    created_at: datetime


class RequestIn(StrictModel):
    client_id: int
    body: str = Field(min_length=10, max_length=20000)
    subject: str = Field(default="", max_length=200)
    author: str = Field(default="", max_length=160)
    received_at: Optional[datetime] = None
    source: Literal["manual"] = "manual"


class CommitmentOut(StrictModel):
    id: int
    request_id: int
    client_id: int
    title: str
    source_phrase: str
    source_start: int
    source_end: int
    requested_date: Optional[date]
    feasible_date: Optional[date]
    agreed_date: Optional[date]
    needed_skills: list[str]
    estimated_hours: float
    status: str
    conflict_reason: Optional[str]
    explanation: str
    owner_employee_id: Optional[int]
    task_id: Optional[int]
    fallback_reason: Optional[str]
    created_at: datetime


class RequestOut(StrictModel):
    id: int
    client_id: int
    client_name: str
    source: str
    author: str
    subject: str
    body: str
    message_id: Optional[str]
    received_at: datetime
    fallback_reason: Optional[str]
    ai_model: Optional[str]
    project_id: Optional[int]
    created_at: datetime
    commitments: list[CommitmentOut]
    changes: list[ChangeOut] = []  # follow-up messages, newest first (ChangeRelay)


class ConfirmIn(StrictModel):
    agreed_date: date


class DeclineIn(StrictModel):
    reason: str = Field(min_length=3, max_length=500)


class SyncOut(StrictModel):
    fetched: int
    created: int
    duplicates: int
    clients_created: int
    fallback_reason: Optional[str]
