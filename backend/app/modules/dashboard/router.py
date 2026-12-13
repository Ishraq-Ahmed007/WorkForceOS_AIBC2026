"""Dashboard summary: KPIs, department workload, recent activity, work waiting for review."""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.ai.service import get_ai_status
from app.core.scoping import scoped_select
from app.core import permissions as P
from app.deps import RequestContext, get_current_context, get_db
from app.modules.audit.models import AuditLog
from app.modules.audit.service import AuditNames, describe
from app.modules.audit.visibility import PRIVATE_PREFIXES
from app.modules.employees.service import list_employees
from app.modules.orgs.models import Department
from app.modules.projects.models import Project
from app.modules.tasks.models import Task

router = APIRouter(prefix="/api", tags=["dashboard"])


class Kpis(BaseModel):
    employees: int
    employees_available: int
    active_projects: int
    open_tasks: int
    unassigned_tasks: int  # open tasks nobody has been given yet
    in_review: int  # finished work waiting for a reviewer
    avg_workload: float  # mean workload ratio of employees who are available at all


class DepartmentWorkload(BaseModel):
    id: int
    name: str
    headcount: int
    avg_workload: float


class ActivityItem(BaseModel):
    id: int
    created_at: datetime
    actor_type: str
    action: str
    entity_type: str
    entity_id: Optional[int]
    description: str  # plain sentence, e.g. "Elena Petrova assigned 'API spec' to Aisha Rahman"
    link: Optional[str]


class ReviewItem(BaseModel):
    task_id: int
    title: str
    project_id: int
    project_title: str
    assignee_name: Optional[str]


class DashboardOut(BaseModel):
    demo_ai_mode: bool
    kpis: Kpis
    departments: list[DepartmentWorkload]
    recent_activity: list[ActivityItem]
    # Only reviewers see the queue; everyone sees the count in kpis.
    review_queue: list[ReviewItem]


def _count(db: Session, query) -> int:
    return db.scalar(select(func.count()).select_from(query.subquery())) or 0


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    employees = list_employees(db, ctx)
    available = [e for e in employees if e.availability > 0]
    open_q = scoped_select(Task, ctx).where(Task.status != "done")
    review_q = scoped_select(Task, ctx).where(Task.status == "review")

    kpis = Kpis(
        employees=len(employees),
        employees_available=len(available),
        active_projects=_count(db, scoped_select(Project, ctx).where(Project.status == "active")),
        open_tasks=_count(db, open_q),
        unassigned_tasks=_count(db, open_q.where(Task.assignee_id.is_(None))),
        in_review=_count(db, review_q),
        avg_workload=round(sum(e.workload_ratio for e in available) / len(available), 2) if available else 0.0,
    )

    departments = []
    for d in db.scalars(scoped_select(Department, ctx).order_by(Department.id)):
        members = [e for e in employees if e.department_id == d.id]
        working = [e for e in members if e.availability > 0]
        departments.append(DepartmentWorkload(
            id=d.id, name=d.name, headcount=len(members),
            avg_workload=round(sum(e.workload_ratio for e in working) / len(working), 2) if working else 0.0))

    # Recent activity. Employees never see private review, lesson-archive or administration activity.
    feed = scoped_select(AuditLog, ctx)
    if not ctx.can(P.AUDIT_VIEW):
        feed = feed.where(~or_(*[AuditLog.action.startswith(p) for p in PRIVATE_PREFIXES]))
    activity = list(db.scalars(feed.order_by(AuditLog.id.desc()).limit(10)))
    names = AuditNames(db, ctx.org_id) if activity else None
    queue = list(db.scalars(review_q.order_by(Task.id))) if ctx.can(P.TASKS_REVIEW) else []
    project_titles = {p.id: p.title for p in db.scalars(scoped_select(Project, ctx).where(
        Project.id.in_({t.project_id for t in queue})))} if queue else {}
    people = {e.id: e.name for e in employees}

    return DashboardOut(
        demo_ai_mode=get_ai_status().mode == "demo",
        kpis=kpis,
        departments=departments,
        recent_activity=[ActivityItem(id=a.id, created_at=a.created_at, actor_type=a.actor_type, action=a.action,
                                      entity_type=a.entity_type, entity_id=a.entity_id,
                                      description=describe(a, names), link=names.entity(a)[1]) for a in activity],
        review_queue=[ReviewItem(task_id=t.id, title=t.title, project_id=t.project_id,
                                 project_title=project_titles.get(t.project_id, ""),
                                 assignee_name=people.get(t.assignee_id)) for t in queue],
    )
