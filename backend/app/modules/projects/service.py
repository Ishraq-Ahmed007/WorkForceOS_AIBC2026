"""Project business logic. All reads/writes are limited to the caller's workspace.

Write functions only add/flush; the router commits, so a failure anywhere
rolls back the whole operation.
"""
from datetime import date, datetime, time, timezone
from typing import Optional

from sqlalchemy import case, func, select
from sqlalchemy.orm import Session

from app.core.scoping import get_scoped_or_404, scoped_select
from app.deps import RequestContext
from app.modules.audit import service as audit
from app.modules.employees.models import Employee, Skill
from app.modules.projects.models import Project
from app.modules.projects.schemas import ProjectCreate, ProjectDetail, ProjectSummary, ProjectTaskOut, TaskCreate
from app.modules.tasks.models import Task
from app.modules.tasks.service import work_by_task


class ProjectConflict(RuntimeError):
    """409: the project is not in a state that allows this."""


class ProjectInvalid(ValueError):
    """422: the request can't be applied as submitted."""


def end_of_day(day: Optional[date]) -> Optional[datetime]:
    return datetime.combine(day, time(23, 59), tzinfo=timezone.utc) if day else None


def org_skill_names(db: Session, ctx: RequestContext) -> dict[str, str]:
    """lowercase name -> the workspace's spelling."""
    return {n.lower(): n for n in db.scalars(select(Skill.name).where(Skill.org_id == ctx.org_id))}


def create_project(db: Session, ctx: RequestContext, body: ProjectCreate) -> Project:
    project = Project(org_id=ctx.org_id, title=body.title, description=body.description,
                      deadline=end_of_day(body.deadline), created_by_user_id=ctx.user_id, status="active")
    db.add(project)
    db.flush()
    audit.record(db, org_id=ctx.org_id, actor_type="user", actor_id=ctx.user_id, action="project.created",
                 entity_type="project", entity_id=project.id, details={"title": project.title})
    return project


def add_task(db: Session, ctx: RequestContext, project_id: int, body: TaskCreate) -> Task:
    """Add an UNASSIGNED task. Skills must be ones the workspace knows (catches typos)."""
    project = get_scoped_or_404(db, Project, project_id, ctx)
    if project.status != "active":
        raise ProjectConflict("This project is completed, so no tasks can be added")
    known = org_skill_names(db, ctx)
    unknown = [s for s in body.required_skills if s.strip().lower() not in known]
    if unknown:
        raise ProjectInvalid(f"Unknown skill(s): {', '.join(unknown)}. Add them to the workspace first.")
    skills = list(dict.fromkeys(known[s.strip().lower()] for s in body.required_skills))
    task = Task(org_id=ctx.org_id, project_id=project.id, title=body.title, description=body.description,
                required_skills=skills, estimated_hours=body.estimated_hours, priority=body.priority,
                due_date=end_of_day(body.due_date) or project.deadline, status="todo",
                assignee_type=None, assignee_id=None)
    db.add(task)
    db.flush()
    audit.record(db, org_id=ctx.org_id, actor_type="user", actor_id=ctx.user_id, action="task.created",
                 entity_type="task", entity_id=task.id, details={"project_id": project.id})
    return task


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
    return dict(id=p.id, title=p.title, status=p.status, created_at=p.created_at, deadline=p.deadline,
                task_count=total or 0, open_task_count=open_ or 0, unassigned_task_count=unassigned or 0)


def list_projects(db: Session, ctx: RequestContext) -> list[ProjectSummary]:
    counts = {pid: (n, o, u) for pid, n, o, u in db.execute(_counts_query(ctx))}
    projects = db.scalars(scoped_select(Project, ctx).order_by(Project.id.desc()))
    return [ProjectSummary(**_summary(p, counts)) for p in projects]


def get_project_detail(db: Session, ctx: RequestContext, project_id: int) -> ProjectDetail:
    project = get_scoped_or_404(db, Project, project_id, ctx)
    tasks = list(db.scalars(scoped_select(Task, ctx).where(Task.project_id == project.id).order_by(Task.id)))
    people = {e.id: e.name for e in db.scalars(scoped_select(Employee, ctx).where(
        Employee.id.in_({t.assignee_id for t in tasks if t.assignee_id})))} if tasks else {}
    counts = {pid: (n, o, u) for pid, n, o, u in db.execute(_counts_query(ctx).where(Task.project_id == project.id))}
    work = work_by_task(db, ctx, [t.id for t in tasks])
    return ProjectDetail(
        **_summary(project, counts),
        description=project.description,
        tasks=[ProjectTaskOut(
            id=t.id, title=t.title, description=t.description, required_skills=t.required_skills,
            estimated_hours=t.estimated_hours, priority=t.priority, status=t.status, due_date=t.due_date,
            assignee_type=t.assignee_type, assignee_id=t.assignee_id,
            assignee_name=people.get(t.assignee_id) if t.assignee_id else None,
            rework_count=t.rework_count, completed_at=t.completed_at,
            **work[t.id],
        ) for t in tasks],
    )
