"""Project business logic. All reads/writes are limited to the caller's organization.

Write functions only add/flush; the caller (the pipeline) commits, so a
failure anywhere rolls back the whole operation.
"""
from datetime import date, datetime, time, timezone
from typing import Optional

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.scoping import get_scoped_or_404, scoped_select
from app.deps import RequestContext
from app.modules.agents.models import AIAgent
from app.modules.audit.models import AuditLog
from app.modules.employees.models import Employee, Skill
from app.modules.projects.models import Project
from app.modules.projects.schemas import PlanProvenance, ProjectDetail, ProjectSummary, ProjectTaskOut
from app.modules.tasks.models import Task
from app.modules.tasks.service import work_by_task

PLANNED_ACTION = "project.planned"


def deadline_to_datetime(deadline: Optional[date]) -> Optional[datetime]:
    return datetime.combine(deadline, time(23, 59), tzinfo=timezone.utc) if deadline else None


def org_skill_names(db: Session, ctx: RequestContext) -> list[str]:
    return list(db.scalars(select(Skill.name).where(Skill.org_id == ctx.org_id).order_by(Skill.name)))


def create_project_with_tasks(
    db: Session, ctx: RequestContext, *, title: str, goal_text: str, deadline: Optional[date], tasks: list
) -> Project:
    """Insert the project and its tasks. Tasks start UNASSIGNED; assignment needs manager approval later."""
    due = deadline_to_datetime(deadline)
    project = Project(org_id=ctx.org_id, title=title, goal_text=goal_text, deadline=due,
                      created_by_user_id=ctx.user_id, pipeline_stage="plan")
    db.add(project)
    db.flush()
    for t in tasks:
        db.add(Task(
            org_id=ctx.org_id, project_id=project.id, title=t.title, description=t.description,
            required_skills=list(t.required_skills), estimated_hours=t.estimated_hours,
            priority=t.priority, status="todo", due_date=due,
            assignee_type=None, assignee_id=None,
        ))
    db.flush()
    return project


def _counts_query(ctx: RequestContext):
    return (
        select(
            Task.project_id,
            func.count(),
            func.sum(case((Task.status != "done", 1), else_=0)),
            func.sum(case((Task.assignee_id.is_(None), 1), else_=0)),
        )
        .where(Task.org_id == ctx.org_id)
        .group_by(Task.project_id)
    )


def _summary(p: Project, counts: dict) -> dict:
    total, open_, unassigned = counts.get(p.id, (0, 0, 0))
    return dict(id=p.id, title=p.title, status=p.status, pipeline_stage=p.pipeline_stage,
                created_at=p.created_at, deadline=p.deadline, task_count=total or 0,
                open_task_count=open_ or 0, unassigned_task_count=unassigned or 0)


def list_projects(db: Session, ctx: RequestContext) -> list[ProjectSummary]:
    counts = {pid: (n, o, u) for pid, n, o, u in db.execute(_counts_query(ctx))}
    projects = db.scalars(scoped_select(Project, ctx).order_by(Project.id.desc()))
    return [ProjectSummary(**_summary(p, counts)) for p in projects]


def _assignee_names(db: Session, ctx: RequestContext, tasks: list[Task]) -> dict[tuple[str, int], str]:
    human_ids = {t.assignee_id for t in tasks if t.assignee_type == "human" and t.assignee_id}
    agent_ids = {t.assignee_id for t in tasks if t.assignee_type == "agent" and t.assignee_id}
    names: dict[tuple[str, int], str] = {}
    if human_ids:
        for e in db.scalars(scoped_select(Employee, ctx).where(Employee.id.in_(human_ids))):
            names[("human", e.id)] = e.name
    if agent_ids:
        for a in db.scalars(scoped_select(AIAgent, ctx).where(AIAgent.id.in_(agent_ids))):
            names[("agent", a.id)] = a.name
    return names


def get_project_detail(db: Session, ctx: RequestContext, project_id: int) -> ProjectDetail:
    project = get_scoped_or_404(db, Project, project_id, ctx)
    tasks = list(db.scalars(scoped_select(Task, ctx).where(Task.project_id == project.id).order_by(Task.id)))
    names = _assignee_names(db, ctx, tasks)
    counts = {pid: (n, o, u) for pid, n, o, u in db.execute(_counts_query(ctx).where(Task.project_id == project.id))}

    planned = db.scalar(
        scoped_select(AuditLog, ctx)
        .where(AuditLog.action == PLANNED_ACTION, AuditLog.entity_type == "project", AuditLog.entity_id == project.id)
        .order_by(AuditLog.id.desc())
    )
    plan = PlanProvenance(**planned.details["provenance"]) if planned else None
    work = work_by_task(db, ctx, [t.id for t in tasks])

    return ProjectDetail(
        **_summary(project, counts),
        goal_text=project.goal_text,
        tasks=[ProjectTaskOut(
            id=t.id, title=t.title, description=t.description, required_skills=t.required_skills,
            estimated_hours=t.estimated_hours, priority=t.priority, status=t.status, due_date=t.due_date,
            assignee_type=t.assignee_type, assignee_id=t.assignee_id,
            assignee_name=names.get((t.assignee_type, t.assignee_id)) if t.assignee_type else None,
            rework_count=t.rework_count, completed_at=t.completed_at,
            **work[t.id],
        ) for t in tasks],
        plan=plan,
        plan_summary=planned.details.get("summary") if planned else None,
    )
