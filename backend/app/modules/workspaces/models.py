"""Roles (bundles of permissions), role assignments and invite keys."""
from datetime import datetime
from typing import Optional

from sqlalchemy import JSON, Boolean, DateTime, ForeignKey, Index, Integer, String, false
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScopedMixin


class Role(OrgScopedMixin, Base):
    __tablename__ = "roles"
    __table_args__ = (Index("uq_roles_org_name", "org_id", "name", unique=True),)

    name: Mapped[str] = mapped_column(String(50))
    color: Mapped[str] = mapped_column(String(7), default="#475569")
    permissions: Mapped[list] = mapped_column(JSON, default=list)  # names from app.core.permissions
    position: Mapped[int] = mapped_column(Integer, default=0)  # display order
    # given to everyone who joins; exactly one per workspace, can't be deleted
    is_default: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())


class MemberRole(OrgScopedMixin, Base):
    __tablename__ = "member_roles"
    __table_args__ = (Index("uq_member_roles_user_role", "user_id", "role_id", unique=True),)

    user_id: Mapped[int] = mapped_column(ForeignKey("users.id"), index=True)
    role_id: Mapped[int] = mapped_column(ForeignKey("roles.id"), index=True)


class Invite(OrgScopedMixin, Base):
    """A unique key a manager gives to someone so they can join the workspace.

    Only a SHA-256 hash of the key is stored; the key itself is shown once,
    when it is created. code_hint (its last 4 characters) helps tell keys apart.
    """

    __tablename__ = "invites"

    code_hash: Mapped[str] = mapped_column(String(64), unique=True, index=True)
    code_hint: Mapped[str] = mapped_column(String(4))
    created_by_user_id: Mapped[int] = mapped_column(ForeignKey("users.id"))
    note: Mapped[str] = mapped_column(String(120), default="")  # e.g. "for Rafi, video editor"
    role_ids: Mapped[list] = mapped_column(JSON, default=list)  # roles given on joining (default role if empty)
    # optional: the existing work profile this key is for (skills already recorded)
    employee_id: Mapped[Optional[int]] = mapped_column(ForeignKey("employees.id"), nullable=True)
    title: Mapped[Optional[str]] = mapped_column(String(100), nullable=True)  # position, for a new profile
    department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"), nullable=True)
    max_uses: Mapped[int] = mapped_column(Integer, default=1)
    uses: Mapped[int] = mapped_column(Integer, default=0)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    revoked_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
