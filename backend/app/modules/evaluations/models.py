from typing import Optional

from sqlalchemy import JSON, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScopedMixin


class Evaluation(OrgScopedMixin, Base):
    """Task-specific, evidence-based evaluation.

    A recommendation that requires manager review, never an automated
    employment decision. Dimensions without evidence are marked
    `insufficient_evidence` instead of being scored.
    """

    __tablename__ = "evaluations"

    task_id: Mapped[int] = mapped_column(ForeignKey("tasks.id"), index=True)
    subject_type: Mapped[str] = mapped_column(String(10))  # human | agent
    subject_id: Mapped[int] = mapped_column(Integer)
    # {dimension: {"score": float|None, "evidence": [str], "status": "scored"|"insufficient_evidence"}}
    dimensions: Mapped[dict] = mapped_column(JSON, default=dict)
    overall: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    overall_status: Mapped[str] = mapped_column(String(30))  # scored | insufficient_evidence
    summary: Mapped[str] = mapped_column(Text, default="")
    inputs_snapshot: Mapped[dict] = mapped_column(JSON, default=dict)
    review_status: Mapped[str] = mapped_column(String(20), default="pending_review")  # pending_review | accepted | adjusted | dismissed
    manager_note: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    reviewed_by_user_id: Mapped[Optional[int]] = mapped_column(ForeignKey("users.id"), nullable=True)
