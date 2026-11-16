from typing import Optional

from sqlalchemy import Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScopedMixin


class MemoryItem(OrgScopedMixin, Base):
    """Organizational memory. Search goes through app.modules.memory.search
    (SQLite FTS5 or a portable LIKE fallback); the FTS index is SQLite-only."""

    __tablename__ = "memory_items"

    kind: Mapped[str] = mapped_column(String(30))  # lesson | project_summary
    title: Mapped[str] = mapped_column(String(200))
    content: Mapped[str] = mapped_column(Text)
    source_type: Mapped[Optional[str]] = mapped_column(String(30), nullable=True)
    source_id: Mapped[Optional[int]] = mapped_column(Integer, nullable=True)
