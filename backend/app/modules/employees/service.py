"""Employee read logic. Every query is limited to the caller's organization."""
from collections import defaultdict
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.scoping import get_scoped_or_404, scoped_select
from app.core import permissions as P
from app.deps import RequestContext
from app.modules.employees.models import Employee, EmployeeSkill, Skill
from app.modules.employees.schemas import AssignedTask, EmployeeProfile, EmployeeSummary, SkillLevel
from app.modules.evaluations.models import Evaluation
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
        .where(Task.org_id == org_id, Task.assignee_type == "human", Task.status.in_(OPEN_STATUSES))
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


def can_view_evaluations(ctx: RequestContext, employee_id: int) -> bool:
    return ctx.can(P.EVALUATIONS_MANAGE) or ctx.employee_id == employee_id


def get_employee_profile(db: Session, ctx: RequestContext, employee_id: int) -> EmployeeProfile:
    emp = get_scoped_or_404(db, Employee, employee_id, ctx)
    depts = _department_names(db, ctx)
    hours = open_hours_by_employee(db, ctx.org_id)
    skills = skills_by_employee(db, ctx.org_id)
    tasks = db.scalars(
        scoped_select(Task, ctx)
        .where(Task.assignee_type == "human", Task.assignee_id == emp.id)
        .order_by(Task.id.desc())
    )
    visible = can_view_evaluations(ctx, emp.id)
    evaluations = None
    if visible:
        evaluations = [
            {"id": ev.id, "task_id": ev.task_id, "overall": ev.overall, "overall_status": ev.overall_status,
             "review_status": ev.review_status, "summary": ev.summary}
            for ev in db.scalars(
                scoped_select(Evaluation, ctx)
                .where(Evaluation.subject_type == "human", Evaluation.subject_id == emp.id)
                .order_by(Evaluation.id.desc())
            )
        ]
    return EmployeeProfile(
        **_summary(emp, depts, hours, skills),
        tasks=[AssignedTask(id=t.id, title=t.title, project_id=t.project_id, status=t.status,
                            priority=t.priority, estimated_hours=t.estimated_hours) for t in tasks],
        evaluations_visible=visible,
        evaluations=evaluations,
    )
