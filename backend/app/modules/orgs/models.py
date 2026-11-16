from typing import Optional

from sqlalchemy import ForeignKey, String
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
    """Demo user. `demo_key` is what the frontend's user switcher sends.

    DEMO SECURITY ONLY: there are no passwords. The backend looks up the
    user (and therefore the organization) from this key.
    """

    __tablename__ = "users"

    demo_key: Mapped[str] = mapped_column(String(50), unique=True, index=True)
    name: Mapped[str] = mapped_column(String(100))
    role: Mapped[str] = mapped_column(String(20))  # manager | employee
    employee_id: Mapped[Optional[int]] = mapped_column(ForeignKey("employees.id"), nullable=True)
