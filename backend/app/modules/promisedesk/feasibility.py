"""Deterministic feasibility check for a promised date.

Uses saved skills and open task hours only. It never invents people, capacity or
a date: when the facts are missing it says so in plain language.

A person's free hours by a date = working days until then x hours per day, minus
the open work they already have. The day a message arrives isn't counted, and the
days in WEEKEND_DAYS are not working days.
"""
from dataclasses import dataclass
from datetime import date, timedelta
from math import ceil

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.config import get_settings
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
    free_hours: float  # before the requested date
    earliest: date
    score: int


def nice(day: date) -> str:
    return f"{day:%A} {day.day} {day:%B %Y}"


def _is_working_day(day: date) -> bool:
    return day.weekday() not in get_settings().weekend_numbers


def working_days_until(base: date, day: date) -> int:
    """Working days after `base`, up to and including `day`."""
    return sum(_is_working_day(base + timedelta(days=n)) for n in range(1, (day - base).days + 1))


def _add_working_days(day: date, count: int) -> date:
    while count > 0:
        day += timedelta(days=1)
        count -= _is_working_day(day)
    return day


def check(db: Session, ctx: RequestContext, needed_skills: list[str], estimated_hours: float,
          requested_date: date | None, today: date | None = None,
          reserved: dict[int, float] | None = None, only_employee_id: int | None = None) -> Feasibility:
    """`reserved` holds hours already set aside for other commitments of the same message.

    `only_employee_id` checks one person: the one already doing the work, whatever their saved skills are.
    """
    base = today or date.today()
    skill_text = ", ".join(needed_skills) or "the needed skills"
    if requested_date is None:
        return Feasibility(None, "No date was asked for. Ask the client which date they need.",
                           "A requested date is needed before capacity can be checked.")
    if requested_date < base:
        return Feasibility(None, "That date has passed. Ask the client for a new date.",
                           "Past dates can't be checked against current capacity.")
    if not needed_skills and only_employee_id is None:
        return Feasibility(None,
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

    working_days = working_days_until(base, requested_date)
    candidates: list[_Candidate] = []
    for employee in db.scalars(scoped_select(Employee, ctx).where(Employee.availability > 0)).all():
        levels = by_employee.get(employee.id, {})
        if only_employee_id is not None and employee.id != only_employee_id:
            continue
        if only_employee_id is None and not all(name in levels for name in needed_skills):
            continue
        daily = employee.weekly_capacity_hours * employee.availability / (7 - len(get_settings().weekend_numbers))
        if daily <= 0:
            continue
        busy = open_hours.get(employee.id, 0.0) + (reserved or {}).get(employee.id, 0.0)
        candidates.append(_Candidate(
            employee.id, employee.name, round(max(0.0, working_days * daily - busy), 1),
            _add_working_days(base, max(1, ceil((busy + estimated_hours) / daily - 1e-9))),
            sum(levels.get(name, 0) for name in needed_skills)))
    if not candidates and only_employee_id is not None:
        return Feasibility(None, "The person doing this work isn't available now. Choose someone else or ask for more time.",
                           "Their profile says they are away.")
    if not candidates:
        return Feasibility(None, f"No available person here has all of these skills: {skill_text}.",
                           "Add the missing skill to someone's profile or ask for more time.")

    able = [c for c in candidates if c.free_hours >= estimated_hours]
    if able:
        best = min(able, key=lambda c: (-c.score, -c.free_hours, c.name))
        return Feasibility(requested_date, None,
                           f"{best.name} has {best.free_hours:g} free hours before {nice(requested_date)} "
                           f"and the skills {skill_text}.", best.employee_id)

    best = min(candidates, key=lambda c: (c.earliest, -c.score, c.name))
    return Feasibility(best.earliest,
                       f"{best.name} has only {best.free_hours:g} free hours before {nice(requested_date)}. "
                       f"The earliest realistic date is {nice(best.earliest)}.",
                       f"The commitment needs about {estimated_hours:g} hours of {skill_text}.", best.employee_id)
