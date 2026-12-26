"""People's work profiles. Every query is limited to the caller's organization."""
from collections import defaultdict
from typing import Optional

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.scoping import get_scoped_or_404, scoped_select
from app.deps import RequestContext
from app.modules.audit import service as audit
from app.modules.employees.models import Employee, EmployeeSkill, Skill
from app.modules.employees.schemas import AssignedTask, EmployeeProfile, EmployeeSummary, ProfileEdit, SkillLevel
from app.modules.orgs.models import Department
from app.modules.tasks.models import Task

OPEN_STATUSES = ("todo", "in_progress", "review")


def availability_label(availability: float) -> str:
    if availability <= 0:
        return "unavailable"
    return "available" if availability >= 0.8 else "partial"


def open_hours_by_employee(db: Session, org_id: int) -> dict[int, float]:
    """Sum of estimated hours of each employee's unfinished tasks."""
    rows = db.execute(
        select(Task.assignee_id, func.sum(Task.estimated_hours))
        .where(Task.org_id == org_id, Task.assignee_id.is_not(None), Task.status.in_(OPEN_STATUSES))
        .group_by(Task.assignee_id)
    ).all()
    return {emp_id: float(hours or 0) for emp_id, hours in rows}


def skills_by_employee(db: Session, org_id: int) -> dict[int, list[SkillLevel]]:
    rows = db.execute(
        select(EmployeeSkill.employee_id, Skill.name, Skill.category, EmployeeSkill.level)
        .join(Skill, Skill.id == EmployeeSkill.skill_id)
        .where(EmployeeSkill.org_id == org_id, Skill.org_id == org_id)
        .order_by(EmployeeSkill.level.desc(), Skill.name)
    ).all()
    result: dict[int, list[SkillLevel]] = defaultdict(list)
    for emp_id, name, category, level in rows:
        result[emp_id].append(SkillLevel(name=name, category=category, level=level))
    return result


def _department_names(db: Session, ctx: RequestContext) -> dict[int, str]:
    return {d.id: d.name for d in db.scalars(scoped_select(Department, ctx))}


def _summary(emp: Employee, depts: dict[int, str], hours: dict[int, float],
             skills: dict[int, list[SkillLevel]]) -> dict:
    assigned = hours.get(emp.id, 0.0)
    return dict(
        id=emp.id, name=emp.name, title=emp.title,
        department_id=emp.department_id, department=depts.get(emp.department_id),
        availability=emp.availability, availability_label=availability_label(emp.availability),
        weekly_capacity_hours=emp.weekly_capacity_hours,
        assigned_open_hours=assigned,
        workload_ratio=round(assigned / max(emp.weekly_capacity_hours, 1), 2),
        skills=skills.get(emp.id, []),
    )


def list_employees(db: Session, ctx: RequestContext, department_id: Optional[int] = None) -> list[EmployeeSummary]:
    query = scoped_select(Employee, ctx).order_by(Employee.name)
    if department_id is not None:
        query = query.where(Employee.department_id == department_id)
    depts = _department_names(db, ctx)
    hours = open_hours_by_employee(db, ctx.org_id)
    skills = skills_by_employee(db, ctx.org_id)
    return [EmployeeSummary(**_summary(e, depts, hours, skills)) for e in db.scalars(query)]


def update_profile(db: Session, ctx: RequestContext, employee_id: int, body: ProfileEdit) -> None:
    """Change what matching knows about a person (add/flush only; the router commits).

    A skill the workspace doesn't have yet is added to it. Open suggestions are not
    recalculated here: "Refresh suggestions" on a project does that.
    """
    emp = get_scoped_or_404(db, Employee, employee_id, ctx)
    before = {s.name: s.level for s in skills_by_employee(db, ctx.org_id).get(emp.id, [])}
    known = {s.name.casefold(): s for s in db.scalars(scoped_select(Skill, ctx))}
    emp.title = " ".join(body.title.split())
    emp.weekly_capacity_hours = body.weekly_capacity_hours
    emp.availability = body.availability
    db.execute(delete(EmployeeSkill).where(EmployeeSkill.org_id == ctx.org_id, EmployeeSkill.employee_id == emp.id))
    after = {}
    for wanted in body.skills:
        skill = known.get(wanted.name.casefold())
        if skill is None:
            skill = Skill(org_id=ctx.org_id, name=wanted.name)
            db.add(skill)
            db.flush()
        db.add(EmployeeSkill(org_id=ctx.org_id, employee_id=emp.id, skill_id=skill.id, level=wanted.level))
        after[skill.name] = wanted.level
    audit.record(db, org_id=ctx.org_id, actor_type="user", actor_id=ctx.user_id, action="member.profile_updated",
                 entity_type="employee", entity_id=emp.id,
                 details={"name": emp.name, "skills_before": before, "skills_after": after,
                          "weekly_hours": emp.weekly_capacity_hours, "availability": emp.availability})
    db.flush()


def get_employee_profile(db: Session, ctx: RequestContext, employee_id: int) -> EmployeeProfile:
    emp = get_scoped_or_404(db, Employee, employee_id, ctx)
    depts = _department_names(db, ctx)
    hours = open_hours_by_employee(db, ctx.org_id)
    skills = skills_by_employee(db, ctx.org_id)
    tasks = db.scalars(
        scoped_select(Task, ctx)
        .where(Task.assignee_id == emp.id)
        .order_by(Task.id.desc())
    )
    return EmployeeProfile(
        **_summary(emp, depts, hours, skills),
        tasks=[AssignedTask(id=t.id, title=t.title, project_id=t.project_id, status=t.status,
                            priority=t.priority, estimated_hours=t.estimated_hours) for t in tasks],
    )
