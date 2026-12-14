"""Read-only run log and stored action cards.

Nothing in this module changes workspace data. A specialist proposes a card,
a person confirms it, and the Executor (executor.py) applies it after checking
the current state again.
"""
from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScopedMixin


class AgentRun(OrgScopedMixin, Base):
    """One orchestrator or specialist run, with its tool steps and final cards."""

    __tablename__ = "agent_runs"

    trigger: Mapped[str] = mapped_column(String(20))  # chat | screen | worker | mcp
    playbook: Mapped[Optional[str]] = mapped_column(String(60), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="running")  # running | completed | limited | failed
    model: Mapped[Optional[str]] = mapped_column(String(80), nullable=True)
    fallback_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    step_count: Mapped[int] = mapped_column(Integer, default=0)
    card_ids: Mapped[list] = mapped_column(JSON, default=list)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class AgentRunStep(OrgScopedMixin, Base):
    """One tool call in a run. Inputs and outputs are redacted before storage."""

    __tablename__ = "agent_run_steps"

    run_id: Mapped[int] = mapped_column(ForeignKey("agent_runs.id"), index=True)
    step_no: Mapped[int] = mapped_column(Integer)
    tool: Mapped[str] = mapped_column(String(60))
    kind: Mapped[str] = mapped_column(String(10))  # read | compute | propose
    input: Mapped[dict] = mapped_column(JSON, default=dict)
    output: Mapped[dict] = mapped_column(JSON, default=dict)
    duration_ms: Mapped[int] = mapped_column(Integer, default=0)


class ActionCard(OrgScopedMixin, Base):
    """A proposal waiting for a person's decision. `locked_at` is an internal claim marker."""

    __tablename__ = "action_cards"
    __table_args__ = (Index("uq_action_cards_org_idempotency", "org_id", "idempotency_key", unique=True),)

    run_id: Mapped[Optional[int]] = mapped_column(ForeignKey("agent_runs.id"), index=True, nullable=True)
    kind: Mapped[str] = mapped_column(String(40), index=True)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    summary: Mapped[str] = mapped_column(Text)
    citations: Mapped[list] = mapped_column(JSON, default=list)
    status: Mapped[str] = mapped_column(String(15), default="proposed", index=True)
    proposed_by: Mapped[str] = mapped_column(String(40))  # specialist name, or "system"
    requires_permission: Mapped[str] = mapped_column(String(40))
    idempotency_key: Mapped[str] = mapped_column(String(100))
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    locked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    failure_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    rejected_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    confirmed_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    confirmed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    applied_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
    applied_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    used_rules_fallback: Mapped[bool] = mapped_column(Boolean, default=False)
    fallback_reason: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
