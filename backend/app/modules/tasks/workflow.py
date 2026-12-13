"""Task workflow: assigning a person, doing the work, and reviewing it.

    (unassigned) --assign--> todo --start--> in_progress --submit--> review --accept--> done
                                                  ^                     |
                                                  +------ rework -------+

Rules:
  * Work only happens in an active project; a completed project is read-only.
  * Assign: someone with projects.manage picks a person from the workspace, usually
    one of the matching suggestions. Picking someone else is an "override" and is
    recorded as such. Tasks are never assigned automatically.
  * Start / submit: by the assignee, or by a reviewer acting on their behalf
    (recorded in the audit log).
  * Review: reviewers only, and never their own work. A rating (1-5) is required;
    sending work back needs a comment that says what should change.
  * Every change is an atomic, conditional UPDATE on the task's current state,
    so a double click or a stale page gets a conflict instead of applying twice.
  * Functions only add/flush; the router commits once (all or nothing).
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
from app.modules.memory import service as memory
from app.modules.orgs.models import User
from app.modules.projects.models import Project
from app.modules.tasks.models import AssignmentProposal, Task, TaskArtifact, TaskReview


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
    # Shared with the whole workspace; secrets and contact details are redacted.
    lesson: Optional[str] = Field(default=None, max_length=2000)


def _load(db: Session, ctx: RequestContext, task_id: int) -> tuple[Task, Project]:
    task = get_scoped_or_404(db, Task, task_id, ctx)  # other organizations' tasks look like 404
    project = db.scalar(scoped_select(Project, ctx).where(Project.id == task.project_id))
    if project is None or project.status != "active":
        raise WorkflowConflict("This project is completed")
    return task, project


def _require_human_task(ctx: RequestContext, task: Task) -> None:
    if task.assignee_id is None:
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


class AssignBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    employee_id: int
    reason: Optional[str] = Field(default=None, max_length=1000)  # why, when not the top suggestion


def assign_task(db: Session, ctx: RequestContext, task_id: int, body: AssignBody) -> Task:
    """Give an unassigned task to a person of this workspace.

    The task's undecided suggestions are closed: the chosen person's becomes "approved"; if
    that is not the top suggestion, the top one is marked "overridden"; the rest "rejected".
    Choosing anyone but the top suggestion is recorded as an override.
    """
    if not ctx.can(P.PROJECTS_MANAGE):
        raise WorkflowForbidden("You don't have permission to assign work")
    task, _ = _load(db, ctx, task_id)
    person = db.scalar(scoped_select(Employee, ctx).where(Employee.id == body.employee_id))
    if person is None:
        raise WorkflowInvalid("That person is not in this workspace")
    if person.availability <= 0:
        raise WorkflowInvalid(f"{person.name} is not available for work right now")

    result = db.execute(
        update(Task)
        .where(Task.id == task.id, Task.org_id == ctx.org_id, Task.assignee_id.is_(None), Task.status == "todo")
        .values(assignee_type="human", assignee_id=person.id)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        db.rollback()
        raise WorkflowConflict("This task was assigned already. Reload the page.")
    db.refresh(task)

    now = datetime.now(timezone.utc)
    proposals = list(db.scalars(scoped_select(AssignmentProposal, ctx).where(
        AssignmentProposal.task_id == task.id, AssignmentProposal.status == "proposed")
        .order_by(AssignmentProposal.rank)))
    chosen = next((p for p in proposals if p.candidate_type == "human" and p.candidate_id == person.id), None)
    for p in proposals:
        if p is chosen:
            p.status = "approved"
        elif p is proposals[0]:
            p.status = "overridden"
        else:
            p.status = "rejected"
        p.decided_by_user_id, p.decided_at = ctx.user_id, now

    source = "recommended" if chosen is not None and chosen is proposals[0] else "override"
    reason = (body.reason or "").strip()
    audit.record(db, org_id=ctx.org_id, actor_type="user", actor_id=ctx.user_id, action="task.assigned",
                 entity_type="task", entity_id=task.id,
                 details={"employee_id": person.id, "source": source,
                          **({"rank": chosen.rank} if chosen else {}), **({"reason": reason} if reason else {})})
    db.flush()
    return task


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
    """A reviewer accepts the work (-> done) or sends it back (-> in_progress)."""
    if not ctx.can(P.TASKS_REVIEW):
        raise WorkflowForbidden("You don't have permission to review work")
    task, project = _load(db, ctx, task_id)
    if ctx.employee_id is not None and ctx.employee_id == task.assignee_id:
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
        _move(db, ctx, task, "review", "in_progress", rework_count=Task.rework_count + 1)

    review = TaskReview(org_id=ctx.org_id, task_id=task.id, reviewer_user_id=ctx.user_id,
                        rating=body.rating, comment=comment, outcome=body.outcome)
    db.add(review)
    db.flush()
    audit.record(db, org_id=ctx.org_id, actor_type="user", actor_id=ctx.user_id, action="task.reviewed",
                 entity_type="task", entity_id=task.id,
                 details={"review_id": review.id, "outcome": body.outcome, "rating": body.rating,
                          "has_comment": bool(comment), "assignee_id": task.assignee_id})

    if accepted:
        # Accepted work becomes an organizational lesson (the workspace's memory).
        memory.create_lesson_for_task(db, ctx, task, manager_lesson=body.lesson or "")
        remaining = db.scalar(select(func.count()).select_from(Task).where(
            Task.org_id == ctx.org_id, Task.project_id == project.id, Task.status != "done"))
        if remaining == 0:
            project.status = "completed"
            audit.record(db, org_id=ctx.org_id, actor_type="system", action="project.completed",
                         entity_type="project", entity_id=project.id, details={"last_task_id": task.id})
    db.flush()
    return task
