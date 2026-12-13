"""Task workflow for people, and reviews for everyone's work.

    todo --start--> in_progress --submit--> review --accept--> done
                         ^                     |
                         +------ rework -------+
    (An AI agent's task goes back to "todo" on rework, so the agent can be run again.)

Rules:
  * Work can only happen in a project whose assignments were approved (stage "execute").
  * Start / submit: only for tasks assigned to a PERSON, by that person or by a
    manager acting on their behalf (recorded in the audit log). AI-agent tasks
    move only through agent runs.
  * Review: managers only, and never their own work. A rating (1-5) is required;
    sending work back needs a comment that says what should change.
  * Every change is an atomic, conditional UPDATE on the task's current status,
    so a double click or a stale page gets a conflict instead of applying twice.
  * Functions only add/flush; the router commits once (all or nothing).
  * Reviews are evidence for task-specific evaluations (Day 3). They are not
    employment decisions.
"""
from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.scoping import get_scoped_or_404, scoped_select
from app.core import permissions as P
from app.deps import RequestContext
from app.modules.audit import service as audit
from app.modules.employees.models import Employee
from app.modules.evaluations import service as evaluations
from app.modules.memory import service as memory
from app.modules.orgs.models import User
from app.modules.projects.models import Project
from app.modules.tasks.models import Task, TaskArtifact, TaskReview


class WorkflowConflict(RuntimeError):
    """409: the task or project is not in the state this action needs."""


class WorkflowForbidden(PermissionError):
    """403: this user may not do this."""


class WorkflowInvalid(ValueError):
    """422: the request can't be applied as submitted."""


class SubmitBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    note: Optional[str] = Field(default=None, max_length=5000)


class ReviewBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    rating: int = Field(ge=1, le=5)
    outcome: Literal["accepted", "rework"]
    comment: Optional[str] = Field(default=None, max_length=2000)
    # Optional "lesson learned" for organizational memory (accepted work only).
    # Shared with the whole organization and with AI agents; secrets and contact details are redacted.
    lesson: Optional[str] = Field(default=None, max_length=2000)


def _load(db: Session, ctx: RequestContext, task_id: int) -> tuple[Task, Project]:
    task = get_scoped_or_404(db, Task, task_id, ctx)  # other organizations' tasks look like 404
    project = db.scalar(scoped_select(Project, ctx).where(Project.id == task.project_id))
    if project is None or project.pipeline_stage != "execute":
        if project is not None and project.pipeline_stage == "done":
            raise WorkflowConflict("This project is completed")
        raise WorkflowConflict("Work can only start after a manager has approved the assignments")
    return task, project


def _require_human_task(ctx: RequestContext, task: Task) -> None:
    if task.assignee_type == "agent":
        raise WorkflowConflict("This task belongs to an AI agent. Use 'Run AI agent' instead.")
    if task.assignee_type != "human" or task.assignee_id is None:
        raise WorkflowConflict("This task is not assigned to anyone yet")
    if not ctx.can(P.TASKS_REVIEW) and ctx.employee_id != task.assignee_id:
        raise WorkflowForbidden("Only the assignee or someone who reviews work can update this task")


def _move(db: Session, ctx: RequestContext, task: Task, expected: str, new: str, **values) -> None:
    """Atomically change the status. Only succeeds while the task is still in `expected`."""
    result = db.execute(
        update(Task)
        .where(Task.id == task.id, Task.org_id == ctx.org_id, Task.status == expected)
        .values(status=new, **values)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        db.refresh(task)
        raise WorkflowConflict(f"This task is '{task.status}' now, so this action no longer applies. Reload the page.")
    db.refresh(task)


def _behalf(ctx: RequestContext, task: Task) -> dict:
    """Audit detail when a manager acts for the assignee."""
    return {} if ctx.employee_id == task.assignee_id else {"on_behalf_of_employee_id": task.assignee_id}


def start_task(db: Session, ctx: RequestContext, task_id: int) -> Task:
    task, _ = _load(db, ctx, task_id)
    _require_human_task(ctx, task)
    _move(db, ctx, task, "todo", "in_progress")
    audit.record(db, org_id=ctx.org_id, actor_type="user", actor_id=ctx.user_id, action="task.started",
                 entity_type="task", entity_id=task.id, details=_behalf(ctx, task))
    db.flush()
    return task


def submit_task(db: Session, ctx: RequestContext, task_id: int, body: SubmitBody) -> Task:
    """The work is finished and handed over for review. An optional note is saved as a document."""
    task, _ = _load(db, ctx, task_id)
    _require_human_task(ctx, task)
    _move(db, ctx, task, "in_progress", "review")

    note = (body.note or "").strip()
    if note:
        if ctx.employee_id != task.assignee_id:  # be clear about who actually wrote the note
            writer = db.get(User, ctx.user_id)
            assignee = db.scalar(scoped_select(Employee, ctx).where(Employee.id == task.assignee_id))
            note = f"Recorded by {writer.name} on behalf of {assignee.name if assignee else 'the assignee'}.\n\n{note}"
        db.add(TaskArtifact(org_id=ctx.org_id, task_id=task.id, produced_by_type="human",
                            produced_by_id=task.assignee_id, kind="note", content=note))
    audit.record(db, org_id=ctx.org_id, actor_type="user", actor_id=ctx.user_id, action="task.submitted",
                 entity_type="task", entity_id=task.id, details={"has_note": bool(note), **_behalf(ctx, task)})
    db.flush()
    return task


def review_task(db: Session, ctx: RequestContext, task_id: int, body: ReviewBody) -> Task:
    """A manager accepts the work (-> done) or sends it back (-> in_progress, or todo for an agent)."""
    if not ctx.can(P.TASKS_REVIEW):
        raise WorkflowForbidden("You don't have permission to review work")
    task, project = _load(db, ctx, task_id)
    if task.assignee_type == "human" and ctx.employee_id is not None and ctx.employee_id == task.assignee_id:
        raise WorkflowForbidden("You can't review your own work. Another manager has to review it.")
    comment = (body.comment or "").strip()
    if body.outcome == "rework" and len(comment) < 3:
        raise WorkflowInvalid("Say what needs to change when sending work back")
    if body.outcome == "rework" and (body.lesson or "").strip():
        raise WorkflowInvalid("A lesson can only be recorded when the work is accepted")

    accepted = body.outcome == "accepted"
    if accepted:
        _move(db, ctx, task, "review", "done", completed_at=datetime.now(timezone.utc))
    else:
        back_to = "todo" if task.assignee_type == "agent" else "in_progress"
        _move(db, ctx, task, "review", back_to, rework_count=Task.rework_count + 1)

    review = TaskReview(org_id=ctx.org_id, task_id=task.id, reviewer_user_id=ctx.user_id,
                        rating=body.rating, comment=comment, outcome=body.outcome)
    db.add(review)
    db.flush()
    audit.record(db, org_id=ctx.org_id, actor_type="user", actor_id=ctx.user_id, action="task.reviewed",
                 entity_type="task", entity_id=task.id,
                 details={"review_id": review.id, "outcome": body.outcome, "rating": body.rating,
                          "has_comment": bool(comment), "assignee_type": task.assignee_type,
                          "assignee_id": task.assignee_id})

    if accepted:
        # The pipeline's "evaluate" step: a task-specific evaluation from the recorded evidence,
        # created in this same transaction and left pending for a manager's review.
        evaluations.generate_for_task(db, ctx, task)
        # The pipeline's "remember" step: accepted work becomes an organizational lesson.
        memory.create_lesson_for_task(db, ctx, task, manager_lesson=body.lesson or "")
        remaining = db.scalar(select(func.count()).select_from(Task).where(
            Task.org_id == ctx.org_id, Task.project_id == project.id, Task.status != "done"))
        if remaining == 0:
            project.status = "completed"
            project.pipeline_stage = "done"
            audit.record(db, org_id=ctx.org_id, actor_type="system", action="project.completed",
                         entity_type="project", entity_id=project.id, details={"last_task_id": task.id})
    db.flush()
    return task
