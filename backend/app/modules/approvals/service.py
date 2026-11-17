"""Manager approval of proposed assignments.

Guarantees:
  * Tasks are assigned ONLY here, ONLY by a manager, ONLY for the approval
    request (version of the recommendations) the manager actually reviewed.
  * Duplicate submissions are safe: the request is claimed with ONE atomic,
    conditional UPDATE (`... WHERE status = 'pending'`). The database applies
    it to at most one caller; any second or concurrent submission sees 0
    rows changed and gets a conflict. Nothing is assigned twice.
  * All-or-nothing: functions only add/flush; the caller commits once. Any
    validation error rolls back the claim, the assignments and the audit rows.
  * Re-running allocation while approval is pending SUPERSEDES the old
    request, so approving an outdated view is rejected.
"""
from datetime import datetime, timezone
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.scoping import get_scoped_or_404, scoped_select
from app.deps import RequestContext
from app.modules.agents.models import AgentRun, AIAgent
from app.modules.approvals.models import ApprovalRequest
from app.modules.audit import service as audit
from app.modules.employees.models import Employee
from app.modules.projects.models import Project
from app.modules.tasks.models import AssignmentProposal, Task

KIND = "assignment_batch"
SENSITIVE_KIND = "sensitive_tool"


class ApprovalNotFound(LookupError):
    """404: no such approval request in the caller's organization."""


class ApprovalConflict(RuntimeError):
    """409: already decided, superseded, or the project is in the wrong stage."""


class ApprovalInvalid(ValueError):
    """422: the decision can't be applied as submitted."""


class Override(BaseModel):
    model_config = ConfigDict(extra="forbid")

    task_id: int
    candidate_type: Literal["human", "agent"]
    candidate_id: int
    reason: str = Field(min_length=3, max_length=500)


class ApproveBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approval_id: int
    overrides: list[Override] = []


class RejectBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    approval_id: int
    reason: str = Field(min_length=3, max_length=500)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _pending_requests(db: Session, ctx: RequestContext, project_id: int) -> list[ApprovalRequest]:
    return list(db.scalars(scoped_select(ApprovalRequest, ctx).where(
        ApprovalRequest.kind == KIND, ApprovalRequest.ref_type == "project",
        ApprovalRequest.ref_id == project_id, ApprovalRequest.status == "pending")))


def latest_request(db: Session, ctx: RequestContext, project_id: int) -> Optional[ApprovalRequest]:
    return db.scalar(scoped_select(ApprovalRequest, ctx).where(
        ApprovalRequest.kind == KIND, ApprovalRequest.ref_type == "project", ApprovalRequest.ref_id == project_id,
    ).order_by(ApprovalRequest.id.desc()))


# ------------------------------------------------------------- request
def request_approval(db: Session, ctx: RequestContext, project: Project) -> ApprovalRequest:
    """Open a pending approval for the current proposals; supersede any older pending one."""
    if project.pipeline_stage != "request_approval":
        raise ApprovalConflict(f"Cannot request approval in stage {project.pipeline_stage!r}")
    for old in _pending_requests(db, ctx, project.id):
        old.status = "superseded"
        old.payload = {**old.payload, "superseded_at": _now()}

    task_ids = [t for (t,) in db.execute(
        scoped_select(Task, ctx).with_only_columns(Task.id).where(Task.project_id == project.id))]
    proposal_ids = [p for (p,) in db.execute(
        scoped_select(AssignmentProposal, ctx).with_only_columns(AssignmentProposal.id)
        .where(AssignmentProposal.task_id.in_(task_ids), AssignmentProposal.status == "proposed")
        .order_by(AssignmentProposal.id))] if task_ids else []

    request = ApprovalRequest(org_id=ctx.org_id, kind=KIND, ref_type="project", ref_id=project.id,
                              payload={"proposal_ids": proposal_ids, "requested_at": _now()}, status="pending")
    db.add(request)
    db.flush()
    project.pipeline_stage = "awaiting_approval"
    audit.record(db, org_id=ctx.org_id, actor_type="system", action="approval.requested",
                 entity_type="project", entity_id=project.id,
                 details={"approval_id": request.id, "proposals": len(proposal_ids)})
    return request


# --------------------------------------------------------------- decide
def _claim(db: Session, ctx: RequestContext, project: Project, approval_id: int, new_status: str) -> ApprovalRequest:
    """Atomically move the request from pending to `new_status`. At most one caller can succeed."""
    result = db.execute(
        update(ApprovalRequest)
        .where(ApprovalRequest.id == approval_id, ApprovalRequest.org_id == ctx.org_id,
               ApprovalRequest.kind == KIND, ApprovalRequest.ref_type == "project",
               ApprovalRequest.ref_id == project.id, ApprovalRequest.status == "pending")
        .values(status=new_status, decided_by_user_id=ctx.user_id)
        .execution_options(synchronize_session=False)
    )
    if result.rowcount != 1:
        existing = db.scalar(scoped_select(ApprovalRequest, ctx).where(
            ApprovalRequest.id == approval_id, ApprovalRequest.ref_type == "project",
            ApprovalRequest.ref_id == project.id))
        if existing is None:
            raise ApprovalInvalid("This approval request does not belong to this project")
        raise ApprovalConflict(
            f"This approval request is already {existing.status}. Reload the page to see the current state.")
    request = db.get(ApprovalRequest, approval_id)
    db.refresh(request)
    return request


def _candidate_exists(db: Session, ctx: RequestContext, ctype: str, cid: int) -> Optional[str]:
    """Return the candidate's name if they belong to the caller's org and may take work, else None."""
    if ctype == "human":
        e = db.scalar(scoped_select(Employee, ctx).where(Employee.id == cid))
        return e.name if e else None
    a = db.scalar(scoped_select(AIAgent, ctx).where(AIAgent.id == cid))
    return a.name if a and a.status == "active" else None


def approve(db: Session, ctx: RequestContext, project_id: int, body: ApproveBody) -> dict:
    project = get_scoped_or_404(db, Project, project_id, ctx)
    if project.pipeline_stage != "awaiting_approval":
        raise ApprovalConflict(f"Nothing to approve: project is in stage {project.pipeline_stage!r}")
    request = _claim(db, ctx, project, body.approval_id, "approved")

    tasks = {t.id: t for t in db.scalars(scoped_select(Task, ctx).where(
        Task.project_id == project.id, Task.assignee_id.is_(None), Task.status != "done"))}
    proposals: dict[int, list[AssignmentProposal]] = {}
    for p in db.scalars(scoped_select(AssignmentProposal, ctx).where(
            AssignmentProposal.id.in_(request.payload.get("proposal_ids", [])),
            AssignmentProposal.status == "proposed").order_by(AssignmentProposal.rank)):
        proposals.setdefault(p.task_id, []).append(p)

    overrides: dict[int, Override] = {}
    for o in body.overrides:
        if o.task_id in overrides:
            raise ApprovalInvalid(f"Task {o.task_id} has more than one override")
        if o.task_id not in tasks:
            raise ApprovalInvalid(f"Task {o.task_id} is not an unassigned task of this project")
        if _candidate_exists(db, ctx, o.candidate_type, o.candidate_id) is None:
            raise ApprovalInvalid(
                f"Override for task {o.task_id}: {o.candidate_type} {o.candidate_id} is not an active member of your organization")
        overrides[o.task_id] = o

    missing = [t.title for tid, t in tasks.items() if tid not in overrides and not proposals.get(tid)]
    if missing:
        raise ApprovalInvalid(f"Choose an assignee manually for: {', '.join(missing)}")

    decided_at = datetime.now(timezone.utc)
    decisions = []
    for tid, task in tasks.items():
        props = proposals.get(tid, [])
        o = overrides.get(tid)
        if o:
            chosen = (o.candidate_type, o.candidate_id)
            source, reason = "override", o.reason.strip()
        else:
            chosen = (props[0].candidate_type, props[0].candidate_id)
            source, reason = "recommended", None
        for p in props:
            if (p.candidate_type, p.candidate_id) == chosen:
                p.status = "approved"
            elif p.rank == 1:
                p.status = "overridden"
            else:
                p.status = "rejected"
            p.decided_by_user_id, p.decided_at = ctx.user_id, decided_at

        task.assignee_type, task.assignee_id = chosen
        decision = {"task_id": tid, "assignee_type": chosen[0], "assignee_id": chosen[1],
                    "source": source, "reason": reason,
                    "recommended": [props[0].candidate_type, props[0].candidate_id] if props else None}
        decisions.append(decision)
        audit.record(db, org_id=ctx.org_id, actor_type="user", actor_id=ctx.user_id, action="task.assigned",
                     entity_type="task", entity_id=tid, details=decision)

    request.payload = {**request.payload, "decided_at": decided_at.isoformat(), "decisions": decisions}
    project.pipeline_stage = "execute"
    audit.record(db, org_id=ctx.org_id, actor_type="user", actor_id=ctx.user_id, action="approval.approved",
                 entity_type="project", entity_id=project.id,
                 details={"approval_id": request.id, "assigned": len(decisions),
                          "overrides": sum(d["source"] == "override" for d in decisions)})
    db.flush()
    return {"approval_id": request.id, "assigned": len(decisions), "decisions": decisions}


def reject(db: Session, ctx: RequestContext, project_id: int, body: RejectBody) -> None:
    """Decline the whole batch. Nothing is assigned; the project returns to the allocate stage."""
    project = get_scoped_or_404(db, Project, project_id, ctx)
    if project.pipeline_stage != "awaiting_approval":
        raise ApprovalConflict(f"Nothing to reject: project is in stage {project.pipeline_stage!r}")
    request = _claim(db, ctx, project, body.approval_id, "rejected")
    decided_at = datetime.now(timezone.utc)
    for p in db.scalars(scoped_select(AssignmentProposal, ctx).where(
            AssignmentProposal.id.in_(request.payload.get("proposal_ids", [])))):
        p.status, p.decided_by_user_id, p.decided_at = "rejected", ctx.user_id, decided_at
    request.payload = {**request.payload, "decided_at": decided_at.isoformat(), "reason": body.reason.strip()}
    project.pipeline_stage = "allocate"
    audit.record(db, org_id=ctx.org_id, actor_type="user", actor_id=ctx.user_id, action="approval.rejected",
                 entity_type="project", entity_id=project.id,
                 details={"approval_id": request.id, "reason": body.reason.strip()})
    db.flush()


# ------------------------------------------------- sensitive tool requests
# An AI agent asked to use a sensitive tool (for example request_deployment).
# The tool registry never executes it; it creates one of these requests instead.

APPROVED_NOTE = ("Approved and recorded. WorkforceOS does not perform real deployments in this MVP, "
                 "so nothing was executed.")
REJECTED_NOTE = "Rejected. The tool was not executed."


class DecideBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    reason: Optional[str] = Field(default=None, max_length=500)


def decide_sensitive(db: Session, ctx: RequestContext, approval_id: int, body: DecideBody) -> ApprovalRequest:
    """A manager approves or rejects an agent's sensitive-tool request. Same guarantees as above:
    atomic claim (duplicates get a conflict), one transaction, audited."""
    request = db.scalar(scoped_select(ApprovalRequest, ctx).where(
        ApprovalRequest.id == approval_id, ApprovalRequest.kind == SENSITIVE_KIND))
    if request is None:
        raise ApprovalNotFound("Approval request not found")
    reason = (body.reason or "").strip()
    if body.decision == "reject" and len(reason) < 3:
        raise ApprovalInvalid("A reason is required to reject")

    new_status = "approved" if body.decision == "approve" else "rejected"
    claimed = db.execute(
        update(ApprovalRequest)
        .where(ApprovalRequest.id == approval_id, ApprovalRequest.org_id == ctx.org_id,
               ApprovalRequest.kind == SENSITIVE_KIND, ApprovalRequest.status == "pending")
        .values(status=new_status, decided_by_user_id=ctx.user_id)
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        db.refresh(request)
        raise ApprovalConflict(f"This request is already {request.status}. Reload the page to see the current state.")
    db.refresh(request)

    note = APPROVED_NOTE if new_status == "approved" else REJECTED_NOTE
    decided_at = datetime.now(timezone.utc).isoformat()
    request.payload = {**request.payload, "decided_at": decided_at, "reason": reason or None, "outcome_note": note}

    run = db.scalar(scoped_select(AgentRun, ctx).where(AgentRun.id == request.ref_id))
    if run is not None:
        steps = list(run.tool_calls or [])
        steps.append({"seq": len(steps) + 1, "type": "human", "tool": request.payload.get("tool", ""), "args": {},
                      "status": new_status, "detail": note, "output": {"approval_id": request.id}, "at": decided_at})
        run.tool_calls = steps
        still_waiting = db.scalar(select(func.count()).select_from(ApprovalRequest).where(
            ApprovalRequest.org_id == ctx.org_id, ApprovalRequest.kind == SENSITIVE_KIND,
            ApprovalRequest.ref_type == "agent_run", ApprovalRequest.ref_id == run.id,
            ApprovalRequest.status == "pending"))
        if run.status == "blocked" and not still_waiting:
            run.status = "succeeded"  # its work was done; only the human decision was outstanding

    audit.record(db, org_id=ctx.org_id, actor_type="user", actor_id=ctx.user_id,
                 action=f"sensitive_tool.{new_status}", entity_type="task", entity_id=request.payload.get("task_id"),
                 details={"approval_id": request.id, "tool": request.payload.get("tool"), "run_id": request.ref_id,
                          "agent_id": request.payload.get("agent_id"), "reason": reason or None})
    db.flush()
    return request
