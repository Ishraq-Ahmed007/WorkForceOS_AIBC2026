from typing import Optional

from sqlalchemy import Boolean, ForeignKey, Index, Integer, String, Text, false
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScopedMixin


class MemoryItem(OrgScopedMixin, Base):
    """Organizational memory: lessons learned from ACCEPTED work.

    * Every row belongs to one organization (org_id) and, for lessons, to the
      source task (source_type="task", source_id) and its project (project_id).
    * The database enforces ONE lesson per source task per organization
      (unique index uq_memory_items_org_source), so duplicates are impossible
      even under concurrent requests.
    * Archived lessons are hidden from search and from AI agents, but kept.
    Search goes through app.modules.memory.search (a replaceable interface).
    """

    __tablename__ = "memory_items"
    __table_args__ = (
        Index("uq_memory_items_org_source", "org_id", "source_type", "source_id", unique=True),
    )

    kind: Mapped[str] = mapped_column(String(30))  # lesson | project_summary
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    source_type: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    source_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
    project_id: Mapped[Optional[int]] = mapped_column(ForeignKey("projects.id"), nullable=True, index=True)
    archived: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
