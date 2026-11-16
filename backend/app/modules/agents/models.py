from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScopedMixin


class AIAgent(OrgScopedMixin, Base):
    """An AI 'employee'. It may only call the tools listed in allowed_tools."""

    __tablename__ = "ai_agents"

    name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str] = mapped_column(Text, default="")
    capabilities: Mapped[list] = mapped_column(JSON, default=list)  # skill names
    allowed_tools: Mapped[list] = mapped_column(JSON, default=list)  # tool names
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | paused


class AgentRun(OrgScopedMixin, Base):
    __tablename__ = "agent_runs"

    agent_id: Mapped[int] = mapped_column(ForeignKey("ai_agents.id"), index=True)
    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), index=True)
    status: Mapped[str] = mapped_column(String(20), default="running")  # running | succeeded | failed | blocked
    tool_calls: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    started_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
