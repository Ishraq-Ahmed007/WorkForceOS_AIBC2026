"""Read models for the work done on tasks: saved documents and reviews (workspace-scoped)."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.scoping import scoped_select
from app.core import permissions as P
from app.deps import RequestContext
from app.modules.employees.models import Employee
from app.modules.memory.service import lesson_by_task
from app.modules.orgs.models import User
from app.modules.projects.models import Project
from app.modules.tasks.models import Task, TaskArtifact, TaskReview

KIND_LABELS = {"spec": "Technical specification", "test_plan": "Test plan", "doc": "Document",
               "note": "Completion note"}


class ReviewOut(BaseModel):
    """A manager's review of a task. Rating and comment are private: only reviewers and the
    person whose work it is can see them."""

    id: int
    outcome: str  # accepted | rework
    rating: Optional[int]
    comment: Optional[str]
    reviewer_name: Optional[str]
    created_at: datetime
    details_visible: bool


class TaskBoardItem(BaseModel):
    id: int
    title: str
    project_id: int
    project_title: str
    status: str
    priority: str
    estimated_hours: float
    due_date: Optional[datetime]
    assignee_type: Optional[str]
    assignee_id: Optional[int]
    assignee_name: Optional[str]
    rework_count: int
    completed_at: Optional[datetime]


class ArtifactOut(BaseModel):
    id: int
    kind: str
    title: str
    content: str  # plain text / Markdown. Never executed.
    produced_by_type: str
    produced_by_name: Optional[str]
    created_at: datetime


def artifact_title(kind: str, content: str) -> str:
    first = content.lstrip().splitlines()[0] if content.strip() else ""
    return first.lstrip("# ").strip()[:200] if first.startswith("#") else KIND_LABELS.get(kind, "Document")


def work_by_task(db: Session, ctx: RequestContext, task_ids: list[int]) -> dict[int, dict]:
    """Documents, reviews (newest first) and the lesson for the given tasks of the caller's workspace."""
    work: dict[int, dict] = {tid: {"artifacts": [], "reviews": []} for tid in task_ids}
    if not task_ids:
        return work
    for tid, lesson in lesson_by_task(db, ctx, task_ids).items():
        work[tid]["lesson_id"], work[tid]["lesson_archived"] = lesson.id, lesson.archived
    employees = {e.id: e.name for e in db.scalars(scoped_select(Employee, ctx))}
    users = {u.id: u.name for u in db.scalars(scoped_select(User, ctx))}

    tasks = {t.id: t for t in db.scalars(scoped_select(Task, ctx).where(Task.id.in_(task_ids)))}
    for r in db.scalars(scoped_select(TaskReview, ctx).where(TaskReview.task_id.in_(task_ids))
                        .order_by(TaskReview.id.desc())):
        task = tasks[r.task_id]
        visible = ctx.can(P.TASKS_REVIEW) or (ctx.employee_id is not None and ctx.employee_id == task.assignee_id)
        work[r.task_id]["reviews"].append(ReviewOut(
            id=r.id, outcome=r.outcome, rating=r.rating if visible else None,
            comment=r.comment if visible else None, reviewer_name=users.get(r.reviewer_user_id),
            created_at=r.created_at, details_visible=visible))

    for a in db.scalars(scoped_select(TaskArtifact, ctx).where(TaskArtifact.task_id.in_(task_ids))
                        .order_by(TaskArtifact.id.desc())):
        work[a.task_id]["artifacts"].append(ArtifactOut(
            id=a.id, kind=a.kind, title=artifact_title(a.kind, a.content), content=a.content,
            produced_by_type=a.produced_by_type,
            produced_by_name=employees.get(a.produced_by_id) if a.produced_by_type == "human" else None,
            created_at=a.created_at))
    return work


def list_tasks(db: Session, ctx: RequestContext, mine: bool = False) -> list[TaskBoardItem]:
    """All tasks of the caller's organization (newest project first), or only the caller's own."""
    query = scoped_select(Task, ctx)
    if mine:
        if ctx.employee_id is None:
            return []
        query = query.where(Task.assignee_id == ctx.employee_id)
    projects = {p.id: p for p in db.scalars(scoped_select(Project, ctx))}
    employees = {e.id: e.name for e in db.scalars(scoped_select(Employee, ctx))}
    items = []
    for t in db.scalars(query.order_by(Task.project_id.desc(), Task.id)):
        project = projects.get(t.project_id)
        items.append(TaskBoardItem(
            id=t.id, title=t.title, project_id=t.project_id,
            project_title=project.title if project else "",
            status=t.status, priority=t.priority, estimated_hours=t.estimated_hours, due_date=t.due_date,
            assignee_type=t.assignee_type, assignee_id=t.assignee_id,
            assignee_name=employees.get(t.assignee_id) if t.assignee_id else None,
            rework_count=t.rework_count, completed_at=t.completed_at))
    return items
