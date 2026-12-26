"""PromiseDesk records: clients, original client messages and commitments."""
from datetime import date, datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScopedMixin


class Client(OrgScopedMixin, Base):
    __tablename__ = "promisedesk_clients"
    __table_args__ = (Index("uq_promisedesk_client_email", "org_id", "contact_email", unique=True),)

    name: Mapped[str] = mapped_column(String(120))
    contact_email: Mapped[Optional[str]] = mapped_column(String(180), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")


class ClientRequest(OrgScopedMixin, Base):
    __tablename__ = "promisedesk_requests"
    __table_args__ = (Index("uq_promisedesk_request_message", "org_id", "message_id", unique=True),)

    client_id: Mapped[int] = mapped_column(ForeignKey("promisedesk_clients.id"), index=True)
    source: Mapped[str] = mapped_column(String(12), default="manual")  # manual | imap
    author: Mapped[str] = mapped_column(String(160), default="")
    subject: Mapped[str] = mapped_column(String(200), default="")
    body: Mapped[str] = mapped_column(Text)
    message_id: Mapped[Optional[str]] = mapped_column(String(200), nullable=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    fallback_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    # the language model that read the message (None = the built-in rules)
    ai_model: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    # the project its confirmed commitments become tasks in (None until the first one is confirmed)
    project_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("projects.id", name="fk_promisedesk_requests_project"), nullable=True)


class Commitment(OrgScopedMixin, Base):
    __tablename__ = "promisedesk_commitments"

    request_id: Mapped[int] = mapped_column(ForeignKey("promisedesk_requests.id"), index=True)
    client_id: Mapped[int] = mapped_column(ForeignKey("promisedesk_clients.id"), index=True)
    title: Mapped[str] = mapped_column(String(160))
    source_phrase: Mapped[str] = mapped_column(String(300))
    source_start: Mapped[int] = mapped_column(Integer, default=0)
    source_end: Mapped[int] = mapped_column(Integer, default=0)
    requested_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    feasible_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    agreed_date: Mapped[Optional[date]] = mapped_column(Date, nullable=True)
    needed_skills: Mapped[list] = mapped_column(JSON, default=list)
    estimated_hours: Mapped[float] = mapped_column(Float, default=4.0)
    status: Mapped[str] = mapped_column(String(15), default="draft")  # draft | confirmed | declined
    conflict_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    explanation: Mapped[str] = mapped_column(Text, default="")
    # the task that delivers this promise (None until confirmed)
    task_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("tasks.id", name="fk_promisedesk_commitments_task"), nullable=True, index=True)
    owner_employee_id: Mapped[Optional[int]] = mapped_column(ForeignKey("employees.id"), nullable=True)
    confirmed_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    fallback_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)


class PromiseChange(OrgScopedMixin, Base):
    """ChangeRelay: a client's follow-up message, what it would move, and what a person decided."""

    __tablename__ = "promisedesk_changes"

    request_id: Mapped[int] = mapped_column(ForeignKey("promisedesk_requests.id"), index=True)
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(15), default="proposed")  # proposed | applied | rejected | replaced
    ai_model: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    fallback_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    items: Mapped[list] = mapped_column(JSON, default=list)  # what moves (see changes.ChangeItemOut)
    unchanged: Mapped[list] = mapped_column(JSON, default=list)
    decided_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    decided_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
