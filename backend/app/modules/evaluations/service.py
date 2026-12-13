"""Evaluations: gather evidence, store the engine's result, show it with privacy, record the manager's decision.

Privacy: an evaluation of a PERSON is visible to managers and to that person only.
Evaluations of AI agents are visible to everyone in the organization.
A manager decides on every evaluation (accept / adjust / dismiss), never on their own.
"""
from datetime import datetime, timezone
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.scoping import scoped_select
from app.core import permissions as P
from app.deps import RequestContext
from app.modules.agents.models import AgentRun, AIAgent
from app.modules.audit import service as audit
from app.modules.employees.models import Employee
from app.modules.evaluations import engine
from app.modules.evaluations.models import Evaluation
from app.modules.orgs.models import User
from app.modules.tasks.models import Task, TaskReview


class EvaluationNotFound(LookupError):
    pass


class EvaluationConflict(RuntimeError):
    pass


class EvaluationForbidden(PermissionError):
    pass


class EvaluationInvalid(ValueError):
    pass


class DecisionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["accept", "adjust", "dismiss"]
    note: Optional[str] = Field(default=None, max_length=1000)
    adjusted_overall: Optional[float] = Field(default=None, ge=0, le=1)


class EvaluationOut(BaseModel):
    id: int
    task_id: int
    task_title: str
    project_id: Optional[int]
    subject_type: str
    subject_id: int
    subject_name: Optional[str]
    dimensions: dict[str, Any]
    context: dict[str, Any]  # shown for context, not scored
    overall: Optional[float]  # the system's score (0..1), or None
    final_overall: Optional[float]  # the manager's adjusted score if any, else `overall`
    overall_status: str  # scored | insufficient_evidence
    summary: str
    method_label: str
    disclaimer: str
    review_status: str  # pending_review | accepted | adjusted | dismissed
    manager_note: Optional[str]
    reviewed_by_name: Optional[str]
    created_at: datetime


# ------------------------------------------------------------------ generate
def _collect(db: Session, task: Task, subject_name: str) -> engine.EvidenceInputs:
    reviews = db.scalars(select(TaskReview).where(TaskReview.org_id == task.org_id, TaskReview.task_id == task.id)
                         .order_by(TaskReview.id)).all()
    accepted = next((r for r in reversed(reviews) if r.outcome == "accepted"), None)
    runs_ok = runs_failed = 0
    if task.assignee_type == "agent":
        by_status = dict(db.execute(select(AgentRun.status, func.count()).where(
            AgentRun.org_id == task.org_id, AgentRun.task_id == task.id).group_by(AgentRun.status)).all())
        runs_ok = by_status.get("succeeded", 0) + by_status.get("blocked", 0)
        runs_failed = by_status.get("failed", 0)
    return engine.EvidenceInputs(
        subject_type=task.assignee_type, task_title=task.title, subject_name=subject_name,
        accepted_rating=accepted.rating if accepted else None, review_count=len(reviews),
        rework_count=task.rework_count, due_date=task.due_date, completed_at=task.completed_at,
        runs_ok=runs_ok, runs_failed=runs_failed, estimated_hours=task.estimated_hours, priority=task.priority)


def _subject_name(db: Session, task: Task) -> str:
    model = AIAgent if task.assignee_type == "agent" else Employee
    subject = db.scalar(select(model).where(model.id == task.assignee_id, model.org_id == task.org_id))
    return subject.name if subject else "Unknown"


def generate_for_task(db: Session, ctx: RequestContext, task: Task) -> Evaluation:
    """Create the evaluation of a done task (one per task; an existing one is returned unchanged)."""
    if task.org_id != ctx.org_id:
        raise EvaluationNotFound("Task not found")
    if task.status != "done" or task.assignee_type is None:
        raise EvaluationConflict("Only accepted (done) tasks can be evaluated")
    existing = db.scalar(scoped_select(Evaluation, ctx).where(Evaluation.task_id == task.id))
    if existing is not None:
        return existing
    inputs = _collect(db, task, _subject_name(db, task))
    result = engine.evaluate(inputs)
    snapshot = {k: (v.isoformat() if isinstance(v, datetime) else v) for k, v in vars(inputs).items()}
    evaluation = Evaluation(
        org_id=ctx.org_id, task_id=task.id, subject_type=task.assignee_type, subject_id=task.assignee_id,
        dimensions=result["dimensions"], overall=result["overall"], overall_status=result["overall_status"],
        summary=result["summary"], inputs_snapshot={"method": engine.METHOD, "inputs": snapshot},
        review_status="pending_review")
    db.add(evaluation)
    db.flush()
    audit.record(db, org_id=ctx.org_id, actor_type="system", action="evaluation.generated", entity_type="task",
                 entity_id=task.id, details={"evaluation_id": evaluation.id, "method": engine.METHOD,
                                             "overall_status": evaluation.overall_status, "overall": evaluation.overall})
    return evaluation


# ---------------------------------------------------------------------- read
def can_view(ctx: RequestContext, evaluation: Evaluation) -> bool:
    return ctx.can(P.EVALUATIONS_MANAGE) or evaluation.subject_type == "agent" or ctx.employee_id == evaluation.subject_id


def _outs(db: Session, ctx: RequestContext, evaluations: list[Evaluation]) -> list[EvaluationOut]:
    if not evaluations:
        return []
    tasks = {t.id: t for t in db.scalars(scoped_select(Task, ctx).where(Task.id.in_([e.task_id for e in evaluations])))}
    agents = {a.id: a.name for a in db.scalars(scoped_select(AIAgent, ctx))}
    employees = {e.id: e.name for e in db.scalars(scoped_select(Employee, ctx))}
    users = {u.id: u.name for u in db.scalars(scoped_select(User, ctx))}
    out = []
    for e in evaluations:
        task = tasks.get(e.task_id)
        decision = (e.inputs_snapshot or {}).get("manager_decision", {})
        adjusted = decision.get("adjusted_overall")
        out.append(EvaluationOut(
            id=e.id, task_id=e.task_id, task_title=task.title if task else "", project_id=task.project_id if task else None,
            subject_type=e.subject_type, subject_id=e.subject_id,
            subject_name=(agents if e.subject_type == "agent" else employees).get(e.subject_id),
            dimensions=e.dimensions,
            context={"estimated_hours": task.estimated_hours if task else None, "priority": task.priority if task else None},
            overall=e.overall, final_overall=adjusted if adjusted is not None else e.overall,
            overall_status=e.overall_status, summary=e.summary, method_label=engine.METHOD_LABEL,
            disclaimer=engine.DISCLAIMER, review_status=e.review_status, manager_note=e.manager_note,
            reviewed_by_name=users.get(e.reviewed_by_user_id), created_at=e.created_at))
    return out


def list_evaluations(db: Session, ctx: RequestContext, status: Optional[str] = None) -> list[EvaluationOut]:
    query = scoped_select(Evaluation, ctx).order_by(Evaluation.id.desc())
    if status:
        query = query.where(Evaluation.review_status == status)
    return _outs(db, ctx, [e for e in db.scalars(query) if can_view(ctx, e)])


def by_task(db: Session, ctx: RequestContext, task_ids: list[int]) -> dict[int, tuple[Optional[EvaluationOut], bool]]:
    """task id -> (evaluation the caller may see, or None; True if one exists but is hidden)."""
    rows = list(db.scalars(scoped_select(Evaluation, ctx).where(Evaluation.task_id.in_(task_ids)))) if task_ids else []
    visible = {o.task_id: o for o in _outs(db, ctx, [e for e in rows if can_view(ctx, e)])}
    return {e.task_id: (visible.get(e.task_id), e.task_id not in visible) for e in rows}


# -------------------------------------------------------------------- decide
def decide(db: Session, ctx: RequestContext, evaluation_id: int, body: DecisionBody) -> EvaluationOut:
    if not ctx.can(P.EVALUATIONS_MANAGE):
        raise EvaluationForbidden("You don't have permission to review evaluations")
    evaluation = db.scalar(scoped_select(Evaluation, ctx).where(Evaluation.id == evaluation_id))
    if evaluation is None:
        raise EvaluationNotFound("Evaluation not found")
    if evaluation.subject_type == "human" and ctx.employee_id is not None and ctx.employee_id == evaluation.subject_id:
        raise EvaluationForbidden("You can't review an evaluation of your own work")
    note = (body.note or "").strip()
    if body.decision in ("adjust", "dismiss") and len(note) < 3:
        raise EvaluationInvalid("A reason is required to adjust or dismiss an evaluation")
    if body.decision == "adjust":
        if evaluation.overall_status != "scored":
            raise EvaluationInvalid("There is not enough evidence for a score. Accept or dismiss instead of adjusting.")
        if body.adjusted_overall is None:
            raise EvaluationInvalid("Give the adjusted overall score (0 to 1)")
    elif body.adjusted_overall is not None:
        raise EvaluationInvalid("An adjusted score is only allowed with the 'adjust' decision")

    new_status = {"accept": "accepted", "adjust": "adjusted", "dismiss": "dismissed"}[body.decision]
    claimed = db.execute(
        update(Evaluation)
        .where(Evaluation.id == evaluation.id, Evaluation.org_id == ctx.org_id, Evaluation.review_status == "pending_review")
        .values(review_status=new_status, reviewed_by_user_id=ctx.user_id, manager_note=note or None)
        .execution_options(synchronize_session=False))
    if claimed.rowcount != 1:
        db.rollback()
        db.refresh(evaluation)
        raise EvaluationConflict(f"This evaluation is already {evaluation.review_status}. Reload the page.")
    db.refresh(evaluation)
    evaluation.inputs_snapshot = {**(evaluation.inputs_snapshot or {}), "manager_decision": {
        "decision": body.decision, "adjusted_overall": body.adjusted_overall,
        "decided_at": datetime.now(timezone.utc).isoformat()}}
    audit.record(db, org_id=ctx.org_id, actor_type="user", actor_id=ctx.user_id, action=f"evaluation.{new_status}",
                 entity_type="task", entity_id=evaluation.task_id,
                 details={"evaluation_id": evaluation.id, "system_overall": evaluation.overall,
                          "adjusted_overall": body.adjusted_overall, "has_note": bool(note)})
    db.flush()
    return _outs(db, ctx, [evaluation])[0]
