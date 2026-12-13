from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScopedMixin


class Task(OrgScopedMixin, Base):
    __tablename__ = "tasks"

    project_id: Mapped[int] = mapped_column(ForeignKey("projects.id"), index=True)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str] = mapped_column(Text, default="")
    required_skills: Mapped[list] = mapped_column(JSON, default=list)  # skill names
    estimated_hours: Mapped[float] = mapped_column(Float, default=4.0)
    priority: Mapped[str] = mapped_column(String(10), default="medium")  # low | medium | high
    due_date: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="todo")  # todo | in_progress | review | done
    rework_count: Mapped[int] = mapped_column(Integer, default=0)
    assignee_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)  # an employee; None = unassigned
    completed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class AssignmentProposal(OrgScopedMixin, Base):
    __tablename__ = "assignment_proposals"

    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), index=True)
    candidate_id: Mapped[int] = mapped_column(Integer)  # an employee
    rank: Mapped[int] = mapped_column(Integer)
    score: Mapped[float] = mapped_column(Float)
    score_breakdown: Mapped[dict] = mapped_column(JSON, default=dict)
    explanation: Mapped[str] = mapped_column(Text, default="")
    status: Mapped[str] = mapped_column(String(20), default="proposed")  # proposed | approved | rejected | overridden
    decided_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class TaskArtifact(OrgScopedMixin, Base):
    """Text saved on a task (the completion note written when work is submitted). Never executed."""

    __tablename__ = "task_artifacts"

    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), index=True)
    produced_by_id: Mapped[int] = mapped_column(Integer)  # the employee who wrote it
    kind: Mapped[str] = mapped_column(String(20), default="note")  # note
    content: Mapped[str] = mapped_column(Text)


class TaskReview(OrgScopedMixin, Base):
    __tablename__ = "task_reviews"

    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), index=True)
    reviewer_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    rating: Mapped[int] = mapped_column(Integer)  # 1..5
    comment: Mapped[str] = mapped_column(Text, default="")
    outcome: Mapped[str] = mapped_column(String(20))  # accepted | rework
