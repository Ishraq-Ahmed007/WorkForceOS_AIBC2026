"""AI agent read logic, scoped to the caller's organization."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.scoping import get_scoped_or_404, scoped_select
from app.deps import RequestContext
from app.modules.agents.models import AgentRun, AIAgent
from app.modules.tasks.models import Task


class AgentStats(BaseModel):
    runs_total: int
    runs_succeeded: int
    runs_failed: int
    runs_blocked: int  # stopped because a sensitive tool needed human approval
    success_rate: Optional[float]  # None until the agent has finished a run
    open_tasks: int
    last_run_at: Optional[datetime]


class AgentSummary(BaseModel):
    id: int
    name: str
    description: str
    capabilities: list[str]
    allowed_tools: list[str]
    status: str
    stats: AgentStats


class AgentRunOut(BaseModel):
    id: int
    task_id: int
    status: str
    tool_calls: list
    error: Optional[str]
    started_at: Optional[datetime]
    finished_at: Optional[datetime]


class AgentDetail(AgentSummary):
    recent_runs: list[AgentRunOut]


def _stats(db: Session, ctx: RequestContext, agent_id: int) -> AgentStats:
    by_status = dict(db.execute(
        select(AgentRun.status, func.count())
        .where(AgentRun.org_id == ctx.org_id, AgentRun.agent_id == agent_id)
        .group_by(AgentRun.status)
    ).all())
    last_run = db.scalar(select(func.max(AgentRun.started_at))
                         .where(AgentRun.org_id == ctx.org_id, AgentRun.agent_id == agent_id))
    open_tasks = db.scalar(select(func.count()).select_from(Task).where(
        Task.org_id == ctx.org_id, Task.assignee_type == "agent", Task.assignee_id == agent_id, Task.status != "done"))
    ok, failed = by_status.get("succeeded", 0), by_status.get("failed", 0)
    return AgentStats(
        runs_total=sum(by_status.values()), runs_succeeded=ok, runs_failed=failed,
        runs_blocked=by_status.get("blocked", 0),
        success_rate=round(ok / (ok + failed), 2) if ok + failed else None,
        open_tasks=open_tasks or 0, last_run_at=last_run,
    )


def _summary(db: Session, ctx: RequestContext, a: AIAgent) -> dict:
    return dict(id=a.id, name=a.name, description=a.description, capabilities=a.capabilities,
                allowed_tools=a.allowed_tools, status=a.status, stats=_stats(db, ctx, a.id))


def list_agents(db: Session, ctx: RequestContext) -> list[AgentSummary]:
    return [AgentSummary(**_summary(db, ctx, a)) for a in db.scalars(scoped_select(AIAgent, ctx).order_by(AIAgent.id))]


def get_agent(db: Session, ctx: RequestContext, agent_id: int) -> AgentDetail:
    agent = get_scoped_or_404(db, AIAgent, agent_id, ctx)
    runs = db.scalars(scoped_select(AgentRun, ctx).where(AgentRun.agent_id == agent.id)
                      .order_by(AgentRun.id.desc()).limit(10))
    return AgentDetail(**_summary(db, ctx, agent), recent_runs=[
        AgentRunOut(id=r.id, task_id=r.task_id, status=r.status, tool_calls=r.tool_calls, error=r.error,
                    started_at=r.started_at, finished_at=r.finished_at) for r in runs])
