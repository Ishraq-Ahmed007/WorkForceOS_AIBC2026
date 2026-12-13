"""Dashboard summary: KPIs, department workload, recent activity, pending approvals."""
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
from app.modules.agents.models import AIAgent
from app.modules.approvals.models import ApprovalRequest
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
    agents_active: int
    active_projects: int
    open_tasks: int
    pending_approvals: int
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
    description: str  # plain sentence, e.g. "Elena Petrova approved 9 assignments for 'Partner API Launch'"
    link: Optional[str]


class PendingApproval(BaseModel):
    id: int
    kind: str
    ref_type: str
    ref_id: int
    title: Optional[str]  # project title, or "<agent> requests <tool>: <task>" for sensitive tools
    project_id: Optional[int]  # where a manager can review and decide
    created_at: datetime


class DashboardOut(BaseModel):
    demo_ai_mode: bool
    kpis: Kpis
    departments: list[DepartmentWorkload]
    recent_activity: list[ActivityItem]
    # Only managers see the approval list; employees see the count in kpis.
    pending_approvals: list[PendingApproval]


def _pending(p: ApprovalRequest, project_titles: dict[int, str]) -> PendingApproval:
    if p.ref_type == "project":
        title, project_id = project_titles.get(p.ref_id), p.ref_id
    else:  # an AI agent asked to use a sensitive tool
        payload = p.payload or {}
        title = f"{payload.get('agent_name', 'AI agent')} requests {payload.get('tool', 'a tool')}: {payload.get('task_title', '')}"
        project_id = payload.get("project_id")
    return PendingApproval(id=p.id, kind=p.kind, ref_type=p.ref_type, ref_id=p.ref_id, title=title,
                           project_id=project_id, created_at=p.created_at)


def _count(db: Session, query) -> int:
    return db.scalar(select(func.count()).select_from(query.subquery())) or 0


@router.get("/dashboard", response_model=DashboardOut)
def dashboard(ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    employees = list_employees(db, ctx)
    available = [e for e in employees if e.availability > 0]
    pending_q = scoped_select(ApprovalRequest, ctx).where(ApprovalRequest.status == "pending")

    kpis = Kpis(
        employees=len(employees),
        employees_available=len(available),
        agents_active=_count(db, scoped_select(AIAgent, ctx).where(AIAgent.status == "active")),
        active_projects=_count(db, scoped_select(Project, ctx).where(Project.status == "active")),
        open_tasks=_count(db, scoped_select(Task, ctx).where(Task.status != "done")),
        pending_approvals=_count(db, pending_q),
        avg_workload=round(sum(e.workload_ratio for e in available) / len(available), 2) if available else 0.0,
    )

    departments = []
    for d in db.scalars(scoped_select(Department, ctx).order_by(Department.id)):
        members = [e for e in employees if e.department_id == d.id]
        working = [e for e in members if e.availability > 0]
        departments.append(DepartmentWorkload(
            id=d.id, name=d.name, headcount=len(members),
            avg_workload=round(sum(e.workload_ratio for e in working) / len(working), 2) if working else 0.0))

    # Recent activity: individual agent tool calls are left out (too detailed for a dashboard; they are in
    # the audit log). Employees never see private evaluation, review or lesson-archive activity.
    feed = scoped_select(AuditLog, ctx).where(~AuditLog.action.startswith("agent.tool_"))
    if not ctx.can(P.AUDIT_VIEW):
        feed = feed.where(~or_(*[AuditLog.action.startswith(p) for p in PRIVATE_PREFIXES]))
    activity = list(db.scalars(feed.order_by(AuditLog.id.desc()).limit(10)))
    names = AuditNames(db, ctx.org_id) if activity else None
    approvals = list(db.scalars(pending_q.order_by(ApprovalRequest.id.desc()))) if ctx.can(P.PROJECTS_MANAGE) else []
    project_titles = {p.id: p.title for p in db.scalars(scoped_select(Project, ctx).where(
        Project.id.in_([a.ref_id for a in approvals if a.ref_type == "project"])))} if approvals else {}

    return DashboardOut(
        demo_ai_mode=get_ai_status().mode == "demo",
        kpis=kpis,
        departments=departments,
        recent_activity=[ActivityItem(id=a.id, created_at=a.created_at, actor_type=a.actor_type, action=a.action,
                                      entity_type=a.entity_type, entity_id=a.entity_id,
                                      description=describe(a, names), link=names.entity(a)[1]) for a in activity],
        pending_approvals=[_pending(p, project_titles) for p in approvals],
    )
