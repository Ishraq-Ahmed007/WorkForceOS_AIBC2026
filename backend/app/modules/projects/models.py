from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScopedMixin


class Project(OrgScopedMixin, Base):
    __tablename__ = "projects"

    title: Mapped[str] = mapped_column(String(200))
    goal_text: Mapped[str] = mapped_column(Text)  # the manager's natural-language request
    status: Mapped[str] = mapped_column(String(20), default="active")  # active | completed
    # plan | allocate | awaiting_approval | execute | evaluate | remember | done
    pipeline_stage: Mapped[str] = mapped_column(String(30), default="plan")
    deadline: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    created_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
