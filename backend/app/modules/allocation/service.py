"""Allocation business logic: load org-scoped candidates, run the engine, save proposals.

Rules:
  * Only candidates from the caller's organization are ever considered.
  * Proposals are RECOMMENDATIONS. Tasks are never assigned here; a manager
    must approve first (M4).
  * Re-running allocation replaces this project's still-"proposed" proposals.
  * Functions add/flush only; the pipeline commits (one transaction).
"""
from typing import Optional

from pydantic import BaseModel
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.scoping import get_scoped_or_404, scoped_select
from app.deps import RequestContext
from app.modules.agents.models import AIAgent
from app.modules.allocation import engine
from app.modules.approvals.service import latest_request
from app.modules.audit import service as audit
from app.modules.audit.models import AuditLog
from app.modules.employees.models import Employee
from app.modules.employees.service import OPEN_STATUSES, skills_by_employee
from app.modules.orgs.models import User
from app.modules.projects.models import Project
from app.modules.tasks.models import AssignmentProposal, Task

# Allocation may be (re-)run until a manager approves. Re-running while an
# approval is pending makes the pipeline supersede that approval request.
ALLOCATABLE_STAGES = ("allocate", "request_approval", "awaiting_approval")
ALLOCATED_ACTION = "project.allocated"
EXPLANATION_SOURCE = "Fixed template built from the score breakdown (deterministic, no AI)"


class AllocationNotAllowed(RuntimeError):
    pass


# ---------------------------------------------------------------- loading
def _open_hours(db: Session, org_id: int, assignee_type: str) -> dict[int, float]:
    rows = db.execute(
        select(Task.assignee_id, func.sum(Task.estimated_hours))
        .where(Task.org_id == org_id, Task.assignee_type == assignee_type, Task.status.in_(OPEN_STATUSES))
        .group_by(Task.assignee_id)
    ).all()
    return {i: float(h or 0) for i, h in rows}


def load_candidates(db: Session, ctx: RequestContext) -> list[engine.Candidate]:
    """Humans and AI agents of the caller's org, with only the fields the engine may use."""
    skills = skills_by_employee(db, ctx.org_id)
    human_hours = _open_hours(db, ctx.org_id, "human")
    agent_hours = _open_hours(db, ctx.org_id, "agent")
    humans = [
        engine.Candidate(
            type="human", id=e.id, name=e.name,
            skills={s.name.lower(): s.level for s in skills.get(e.id, [])},
            availability=e.availability, capacity_hours=float(e.weekly_capacity_hours),
            open_hours=human_hours.get(e.id, 0.0),
        )
        for e in db.scalars(scoped_select(Employee, ctx))
    ]
    agents = [
        engine.Candidate(
            type="agent", id=a.id, name=a.name,
            skills={s.lower(): engine.AGENT_SKILL_LEVEL for s in a.capabilities},
            availability=1.0, capacity_hours=engine.AGENT_CAPACITY_HOURS,
            open_hours=agent_hours.get(a.id, 0.0), active=a.status == "active",
        )
        for a in db.scalars(scoped_select(AIAgent, ctx))
    ]
    return humans + agents


def _unassigned_tasks(db: Session, ctx: RequestContext, project_id: int) -> list[Task]:
    return list(db.scalars(
        scoped_select(Task, ctx)
        .where(Task.project_id == project_id, Task.assignee_id.is_(None), Task.status != "done")
        .order_by(Task.id)
    ))


# ------------------------------------------------------------------- write
def run_allocation(db: Session, ctx: RequestContext, project: Project) -> list[engine.TaskAllocation]:
    if project.org_id != ctx.org_id:  # defence in depth; callers already load via scoped queries
        raise AllocationNotAllowed("Project belongs to another organization")
    if project.pipeline_stage not in ALLOCATABLE_STAGES:
        raise AllocationNotAllowed(
            f"Recommendations can only be re-run until the assignments are approved (current stage: {project.pipeline_stage})")

    tasks = _unassigned_tasks(db, ctx, project.id)
    task_ids = [t.id for t in tasks]
    if task_ids:  # replace earlier, not-yet-decided proposals for these tasks
        db.execute(delete(AssignmentProposal).where(
            AssignmentProposal.org_id == ctx.org_id,
            AssignmentProposal.task_id.in_(task_ids),
            AssignmentProposal.status == "proposed",
        ))

    needs = [engine.TaskNeed(id=t.id, title=t.title, required_skills=list(t.required_skills),
                             estimated_hours=t.estimated_hours, priority=t.priority) for t in tasks]
    results = engine.allocate(needs, load_candidates(db, ctx))

    for r in results:
        for rank, s in enumerate(r.ranked, start=1):
            db.add(AssignmentProposal(
                org_id=ctx.org_id, task_id=r.task.id, candidate_type=s.candidate.type,
                candidate_id=s.candidate.id, rank=rank, score=s.score,
                score_breakdown=s.breakdown, explanation=s.explanation, status="proposed",
            ))

    project.pipeline_stage = "request_approval"
    audit.record(
        db, org_id=ctx.org_id, actor_type="system", action=ALLOCATED_ACTION,
        entity_type="project", entity_id=project.id,
        details={
            "method": engine.METHOD,
            "weights": engine.WEIGHTS,
            "tasks": {
                str(r.task.id): {
                    "eligible": r.eligible_count,
                    "excluded": r.excluded,
                    "top": [[s.candidate.type, s.candidate.id, s.score] for s in r.ranked],
                }
                for r in results
            },
        },
    )
    db.flush()
    return results


# -------------------------------------------------------------------- read
class ProposalOut(BaseModel):
    id: int
    rank: int
    candidate_type: str
    candidate_id: int
    candidate_name: str
    score: float
    breakdown: dict
    explanation: str
    status: str


class TaskProposalsOut(BaseModel):
    task_id: int
    title: str
    required_skills: list[str]
    estimated_hours: float
    priority: str
    status: str
    assignee_type: Optional[str]
    assignee_id: Optional[int]
    eligible_count: Optional[int]
    excluded: dict[str, int]
    needs_manual_assignment: bool  # no eligible candidate was found
    proposals: list[ProposalOut]


class ApprovalOut(BaseModel):
    id: int
    status: str  # pending | approved | rejected | superseded
    requested_at: Optional[str]
    decided_at: Optional[str]
    decided_by_name: Optional[str]
    reason: Optional[str]  # set when the batch was rejected


class ProjectProposalsOut(BaseModel):
    project_id: int
    pipeline_stage: str
    method: Optional[str]
    weights: Optional[dict[str, float]]
    explanation_source: str
    approval: Optional[ApprovalOut]  # the latest approval request for these recommendations
    tasks: list[TaskProposalsOut]


def _candidate_names(db: Session, ctx: RequestContext) -> dict[tuple[str, int], str]:
    names = {("human", e.id): e.name for e in db.scalars(scoped_select(Employee, ctx))}
    names.update({("agent", a.id): a.name for a in db.scalars(scoped_select(AIAgent, ctx))})
    return names


def get_project_proposals(db: Session, ctx: RequestContext, project_id: int) -> ProjectProposalsOut:
    project = get_scoped_or_404(db, Project, project_id, ctx)
    tasks = list(db.scalars(scoped_select(Task, ctx).where(Task.project_id == project.id).order_by(Task.id)))

    # Show the proposals of the latest approval request (the version a manager
    # reviews or decided on). Before any request exists, show pending proposals.
    request = latest_request(db, ctx, project.id)
    query = scoped_select(AssignmentProposal, ctx).where(AssignmentProposal.task_id.in_([t.id for t in tasks]))
    if request is not None:
        query = query.where(AssignmentProposal.id.in_(request.payload.get("proposal_ids", [])))
    else:
        query = query.where(AssignmentProposal.status == "proposed")
    proposals = db.scalars(query.order_by(AssignmentProposal.task_id, AssignmentProposal.rank)) if tasks else []

    approval = None
    if request is not None:
        decider = db.get(User, request.decided_by_user_id) if request.decided_by_user_id else None
        approval = ApprovalOut(
            id=request.id, status=request.status, requested_at=request.payload.get("requested_at"),
            decided_at=request.payload.get("decided_at"),
            decided_by_name=decider.name if decider and decider.org_id == ctx.org_id else None,
            reason=request.payload.get("reason"),
        )
    by_task: dict[int, list[AssignmentProposal]] = {}
    for p in proposals:
        by_task.setdefault(p.task_id, []).append(p)

    last_run = db.scalar(
        scoped_select(AuditLog, ctx)
        .where(AuditLog.action == ALLOCATED_ACTION, AuditLog.entity_type == "project", AuditLog.entity_id == project.id)
        .order_by(AuditLog.id.desc())
    )
    run_tasks = last_run.details.get("tasks", {}) if last_run else {}
    names = _candidate_names(db, ctx)

    out = []
    for t in tasks:
        info = run_tasks.get(str(t.id))
        props = by_task.get(t.id, [])
        out.append(TaskProposalsOut(
            task_id=t.id, title=t.title, required_skills=t.required_skills, estimated_hours=t.estimated_hours,
            priority=t.priority, status=t.status, assignee_type=t.assignee_type, assignee_id=t.assignee_id,
            eligible_count=info["eligible"] if info else None,
            excluded=info["excluded"] if info else {},
            needs_manual_assignment=bool(info) and info["eligible"] == 0,
            proposals=[ProposalOut(
                id=p.id, rank=p.rank, candidate_type=p.candidate_type, candidate_id=p.candidate_id,
                candidate_name=names.get((p.candidate_type, p.candidate_id), "Unknown"),
                score=p.score, breakdown=p.score_breakdown, explanation=p.explanation, status=p.status,
            ) for p in props],
        ))
    return ProjectProposalsOut(
        project_id=project.id, pipeline_stage=project.pipeline_stage,
        method=last_run.details.get("method") if last_run else None,
        weights=last_run.details.get("weights") if last_run else None,
        explanation_source=EXPLANATION_SOURCE, approval=approval, tasks=out,
    )
