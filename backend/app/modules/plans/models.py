from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, IdMixin, OrgScopedMixin


class Subscription(OrgScopedMixin, Base):
    """The workspace's plan. One row per workspace. An expired paid plan acts as Free."""

    __tablename__ = "subscriptions"
    __table_args__ = (Index("uq_subscriptions_org", "org_id", unique=True),)

    plan: Mapped[str] = mapped_column(String(20), default="free")
    period_end: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)  # None = no end
    source: Mapped[str] = mapped_column(String(20), default="free")  # free | licence


class Licence(IdMixin, Base):
    """A licence code issued by the AgentAxis operator. Only its hash is stored; usable once."""

    __tablename__ = "licences"

    code_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    code_hint: Mapped[str] = mapped_column(String(4))
    plan: Mapped[str] = mapped_column(String(20))
    months: Mapped[int] = mapped_column(Integer)
    note: Mapped[str] = mapped_column(String(120), default="")
    redeemed_org_id: Mapped[Optional[int]] = mapped_column(ForeignKey("organizations.id"), nullable=True)
    redeemed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)


class UsageCounter(OrgScopedMixin, Base):
    """How much of a monthly allowance a workspace used, per metric and month ("2026-12")."""

    __tablename__ = "usage_counters"
    __table_args__ = (Index("uq_usage_org_metric_period", "org_id", "metric", "period", unique=True),)

    metric: Mapped[str] = mapped_column(String(40))
    period: Mapped[str] = mapped_column(String(7))
    count: Mapped[int] = mapped_column(Integer, default=0)
