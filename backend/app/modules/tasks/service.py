"""Read models for the work done on tasks: saved artifacts and AI-agent runs (org-scoped)."""
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core.scoping import scoped_select
from app.deps import RequestContext
from app.modules.agents.models import AgentRun, AIAgent
from app.modules.approvals.models import ApprovalRequest
from app.modules.employees.models import Employee
from app.modules.orgs.models import User
from app.modules.tasks.models import TaskArtifact

SENSITIVE_KIND = "sensitive_tool"
KIND_LABELS = {"spec": "Technical specification", "test_plan": "Test plan", "doc": "Document"}


class ArtifactOut(BaseModel):
    id: int
    kind: str
    title: str
    content: str  # plain text / Markdown. Never executed.
    produced_by_type: str
    produced_by_name: Optional[str]
    created_at: datetime


class SensitiveRequestOut(BaseModel):
    approval_id: int
    tool: str
    args: dict[str, Any]
    status: str  # pending | approved | rejected
    reason: Optional[str]
    note: Optional[str]  # what happened after the decision
    decided_by_name: Optional[str]


class AgentRunOut(BaseModel):
    id: int
    task_id: int
    agent_id: int
    agent_name: Optional[str]
    status: str  # running | succeeded | blocked | failed
    error: Optional[str]
    started_at: Optional[datetime]
    finished_at: Optional[datetime]
    generated_by: Optional[str]  # e.g. "Demo AI mode: fixed template (not a language model)"
    steps: list[dict[str, Any]]
    sensitive_requests: list[SensitiveRequestOut]


def artifact_title(kind: str, content: str) -> str:
    first = content.lstrip().splitlines()[0] if content.strip() else ""
    return first.lstrip("# ").strip()[:200] if first.startswith("#") else KIND_LABELS.get(kind, "Document")


def work_by_task(db: Session, ctx: RequestContext, task_ids: list[int]) -> dict[int, dict[str, list]]:
    """Artifacts and agent runs (newest first) for the given tasks of the caller's organization."""
    work: dict[int, dict[str, list]] = {tid: {"artifacts": [], "agent_runs": []} for tid in task_ids}
    if not task_ids:
        return work
    agents = {a.id: a.name for a in db.scalars(scoped_select(AIAgent, ctx))}
    employees = {e.id: e.name for e in db.scalars(scoped_select(Employee, ctx))}

    for a in db.scalars(scoped_select(TaskArtifact, ctx).where(TaskArtifact.task_id.in_(task_ids))
                        .order_by(TaskArtifact.id.desc())):
        producer = agents.get(a.produced_by_id) if a.produced_by_type == "agent" else employees.get(a.produced_by_id)
        work[a.task_id]["artifacts"].append(ArtifactOut(
            id=a.id, kind=a.kind, title=artifact_title(a.kind, a.content), content=a.content,
            produced_by_type=a.produced_by_type, produced_by_name=producer, created_at=a.created_at))

    runs = list(db.scalars(scoped_select(AgentRun, ctx).where(AgentRun.task_id.in_(task_ids)).order_by(AgentRun.id.desc())))
    requests: dict[int, list[SensitiveRequestOut]] = {}
    if runs:
        users = {u.id: u.name for u in db.scalars(scoped_select(User, ctx))}
        for r in db.scalars(scoped_select(ApprovalRequest, ctx).where(
                ApprovalRequest.kind == SENSITIVE_KIND, ApprovalRequest.ref_type == "agent_run",
                ApprovalRequest.ref_id.in_([run.id for run in runs])).order_by(ApprovalRequest.id)):
            requests.setdefault(r.ref_id, []).append(SensitiveRequestOut(
                approval_id=r.id, tool=r.payload.get("tool", ""), args=r.payload.get("args", {}), status=r.status,
                reason=r.payload.get("reason"), note=r.payload.get("outcome_note"),
                decided_by_name=users.get(r.decided_by_user_id)))

    for run in runs:
        steps = run.tool_calls or []
        ai_step = next((s for s in steps if s.get("type") == "ai"), None)
        work[run.task_id]["agent_runs"].append(AgentRunOut(
            id=run.id, task_id=run.task_id, agent_id=run.agent_id, agent_name=agents.get(run.agent_id),
            status=run.status, error=run.error, started_at=run.started_at, finished_at=run.finished_at,
            generated_by=ai_step.get("detail") if ai_step else None,
            steps=steps, sensitive_requests=requests.get(run.id, [])))
    return work


def run_out(db: Session, ctx: RequestContext, run: AgentRun) -> AgentRunOut:
    return next(r for r in work_by_task(db, ctx, [run.task_id])[run.task_id]["agent_runs"] if r.id == run.id)
