from typing import Optional

from sqlalchemy import Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base, OrgScopedMixin


class Employee(OrgScopedMixin, Base):
    __tablename__ = "employees"

    department_id: Mapped[Optional[int]] = mapped_column(ForeignKey("departments.id"), nullable=True)
    name: Mapped[str] = mapped_column(String(100))
    title: Mapped[str] = mapped_column(String(100))
    availability: Mapped[float] = mapped_column(Float, default=1.0)  # 0..1
    weekly_capacity_hours: Mapped[int] = mapped_column(Integer, default=40)


class Skill(OrgScopedMixin, Base):
    __tablename__ = "skills"

    name: Mapped[str] = mapped_column(String(100))
    category: Mapped[str] = mapped_column(String(50), default="general")


class EmployeeSkill(OrgScopedMixin, Base):
    __tablename__ = "employee_skills"

    employee_id: Mapped[int] = mapped_column(ForeignKey("employees.id"), index=True)
    skill_id: Mapped[int] = mapped_column(ForeignKey("skills.id"), index=True)
    level: Mapped[int] = mapped_column(Integer)  # 1..5
