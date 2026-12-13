from typing import Optional

from sqlalchemy import Boolean, ForeignKey, Index, String, false
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, IdMixin, OrgScopedMixin


class Organization(IdMixin, Base):
    __tablename__ = "organizations"

    # Stable machine identifier (e.g. "nova-software"). The seed/reset tools
    # identify demo organizations by slug, never by display name.
    slug: Mapped[Optional[str]] = mapped_column(String(60), unique=True, index=True, nullable=True)
    name: Mapped[str] = mapped_column(String(200))
    industry_package: Mapped[str] = mapped_column(String(50), default="software_company")


class Department(OrgScopedMixin, Base):
    __tablename__ = "departments"

    name: Mapped[str] = mapped_column(String(100))


class User(OrgScopedMixin, Base):
    """A MEMBER of one workspace: links a login Account to an organization.

    * Permissions come from the member's roles (app.modules.workspaces) or,
      for the workspace owner, are all granted.
    * employee_id points at the member's work profile (skills, capacity),
      which is what matching, workload and handovers use.
    * status "removed" keeps history readable while blocking all access.
    """

    __tablename__ = "users"
    __table_args__ = (Index("uq_users_org_account", "org_id", "account_id", unique=True),)

    account_id: Mapped[Optional[int]] = mapped_column(ForeignKey("accounts.id"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    is_owner: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    status: Mapped[str] = mapped_column(String(20), default="active", server_default="active")  # active | removed
    employee_id: Mapped[Optional[int]] = mapped_column(ForeignKey("employees.id"), nullable=True)
