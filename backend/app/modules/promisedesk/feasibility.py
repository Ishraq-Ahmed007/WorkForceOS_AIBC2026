"""Deterministic feasibility check for a promised date.

Uses saved skills and open task hours only. It never invents people, capacity or
a date: when the facts are missing it says so in plain language.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from math import ceil

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.scoping import scoped_select
from app.deps import RequestContext
from app.modules.employees.models import Employee, EmployeeSkill, Skill
from app.modules.tasks.models import Task


@dataclass(frozen=True)
class Feasibility:
    feasible_date: date | None
    conflict_reason: str | None
    explanation: str
    owner_employee_id: int | None = None


@dataclass(frozen=True)
class _Candidate:
    employee_id: int
    name: str
    free_hours: float
    capacity: float
    score: int


def _working_day(day: date) -> date:
    while day.weekday() >= 5:
        day += timedelta(days=1)
    return day


def _add_working_days(day: date, count: int) -> date:
    day = _working_day(day)
    for _ in range(count):
        day = _working_day(day + timedelta(days=1))
    return day


def check(db: Session, ctx: RequestContext, needed_skills: list[str], estimated_hours: float,
          requested_date: date | None, today: date | None = None) -> Feasibility:
    base = today or date.today()
    skill_text = ", ".join(needed_skills) or "the needed skills"
    if requested_date is None:
        return Feasibility(None, "No date was asked for. Ask the client which date they need.",
                           "A requested date is needed before capacity can be checked.")
    if requested_date < base:
        return Feasibility(None, "That date has passed. Ask the client for a new date.",
                           "Past dates can't be checked against current capacity.")
    if not needed_skills:
        return Feasibility(requested_date,
                           "I couldn't tell which skills this needs. Add them in the workspace so a date can be checked.",
                           "The message did not name a skill this workspace knows.")

    skill_rows = db.execute(
        select(EmployeeSkill.employee_id, Skill.name, EmployeeSkill.level)
        .join(Skill, Skill.id == EmployeeSkill.skill_id)
        .where(EmployeeSkill.org_id == ctx.org_id, Skill.org_id == ctx.org_id)
    ).all()
    by_employee: dict[int, dict[str, int]] = {}
    for employee_id, name, level in skill_rows:
        by_employee.setdefault(employee_id, {})[name] = level

    open_rows = db.execute(
        select(Task.assignee_id, func.coalesce(func.sum(Task.estimated_hours), 0))
        .where(Task.org_id == ctx.org_id, Task.assignee_id.isnot(None), Task.status != "done")
        .group_by(Task.assignee_id)
    ).all()
    open_hours = {employee_id: float(hours) for employee_id, hours in open_rows}

    candidates: list[_Candidate] = []
    for employee in db.scalars(scoped_select(Employee, ctx).where(Employee.availability > 0)).all():
        levels = by_employee.get(employee.id, {})
        if not all(name in levels for name in needed_skills):
            continue
        capacity = employee.weekly_capacity_hours * employee.availability
        candidates.append(_Candidate(employee.id, employee.name, max(0.0, capacity - open_hours.get(employee.id, 0.0)),
                                     capacity, sum(levels[name] for name in needed_skills)))
    if not candidates:
        return Feasibility(None, f"No available person here has all of these skills: {skill_text}.",
                           "Add the missing skill to someone's profile or ask for more time.",
                           None)

    candidates.sort(key=lambda c: (-c.free_hours, -c.score, c.name))
    best = candidates[0]
    if best.free_hours >= estimated_hours:
        return Feasibility(requested_date, None,
                           f"{best.name} has {best.free_hours:g} free hours before {requested_date.isoformat()} "
                           f"and the skills {skill_text}.", best.employee_id)

    daily = max(1.0, best.capacity / 5)
    extra_days = max(1, ceil((estimated_hours - best.free_hours) / daily))
    earliest = _add_working_days(requested_date, extra_days)
    return Feasibility(earliest,
                       f"{best.name} has only {best.free_hours:g} free hours before {requested_date.isoformat()}. "
                       f"The earliest realistic date is {earliest.isoformat()}.",
                       f"The commitment needs about {estimated_hours:g} hours of {skill_text}.", best.employee_id)
