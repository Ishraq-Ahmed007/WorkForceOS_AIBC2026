from typing import Optional

from sqlalchemy import JSON, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScopedMixin


class ApprovalRequest(OrgScopedMixin, Base):
    __tablename__ = "approval_requests"

    kind: Mapped[str] = mapped_column(String(30))  # assignment_batch | sensitive_tool
    ref_type: Mapped[str] = mapped_column(String(30))  # project | agent_run
    ref_id: Mapped[int] = mapped_column(Integer)
    payload: Mapped[dict] = mapped_column(JSON, default=dict)
    status: Mapped[str] = mapped_column(String(20), default="pending")  # pending | approved | rejected
    decided_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
