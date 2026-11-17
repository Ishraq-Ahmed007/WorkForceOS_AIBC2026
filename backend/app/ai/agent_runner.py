"""Runs ONE AI-agent task, safely.

Steps of a run (all through the permission-checked tool registry):
    read_task_context -> search_memory -> [AI proposes a document] ->
    save_task_artifact -> any actions the AI requested -> update_task_status(review)

Safety rules:
  * Only a task that is assigned to an ACTIVE agent of the caller's organization,
    in a project whose assignments were approved (stage "execute"), can start.
  * Starting is an atomic claim (`UPDATE ... WHERE status = 'todo'`), so two
    clicks or two managers can't run the same task twice.
  * The agent finishes in "review", never "done": a human reviews the result.
  * A sensitive tool is never executed. The run ends as "blocked" until a human
    decides on the approval request.
  * If anything fails, every change of the run is rolled back, the run is
    recorded as "failed" with the reason, and the task returns to "todo".
"""
from datetime import datetime, timezone
from typing import Any, Optional

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.ai.agent_work import generate_work_product
from app.ai.service import AIService
from app.ai.tools.builtin import REGISTRY
from app.ai.tools.registry import ToolCallResult, ToolContext, ToolRegistry
from app.core.scoping import get_scoped_or_404, scoped_select
from app.deps import RequestContext
from app.modules.agents.models import AgentRun, AIAgent
from app.modules.audit import service as audit
from app.modules.projects.models import Project
from app.modules.tasks.models import Task


class AgentRunNotAllowed(RuntimeError):
    """409: this task can't be started by an agent right now."""


class AgentStepFailed(RuntimeError):
    """A step the run depends on did not succeed."""


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _require(result: ToolCallResult) -> ToolCallResult:
    if not result.ok:
        raise AgentStepFailed(f"{result.tool}: {result.status} ({result.detail})")
    return result


def _start(db: Session, ctx: RequestContext, task_id: int) -> tuple[Task, AIAgent, AgentRun]:
    task = get_scoped_or_404(db, Task, task_id, ctx)  # other organizations' tasks look like 404
    if task.assignee_type != "agent" or task.assignee_id is None:
        raise AgentRunNotAllowed("This task is not assigned to an AI agent")
    project = db.scalar(scoped_select(Project, ctx).where(Project.id == task.project_id))
    if project is None or project.pipeline_stage != "execute":
        raise AgentRunNotAllowed("Agents can only start after a manager has approved the assignments")
    agent = db.scalar(scoped_select(AIAgent, ctx).where(AIAgent.id == task.assignee_id))
    if agent is None:
        raise AgentRunNotAllowed("The assigned AI agent was not found in your organization")
    if agent.status != "active":
        raise AgentRunNotAllowed(f"{agent.name} is {agent.status} and can't start work")

    claimed = db.execute(
        update(Task)
        .where(Task.id == task.id, Task.org_id == ctx.org_id, Task.assignee_type == "agent", Task.status == "todo")
        .values(status="in_progress")
        .execution_options(synchronize_session=False)
    )
    if claimed.rowcount != 1:
        db.rollback()
        db.refresh(task)
        raise AgentRunNotAllowed(
            f"This task was already started (status: {task.status}). Only tasks in 'todo' can be started.")
    db.refresh(task)

    run = AgentRun(org_id=ctx.org_id, agent_id=agent.id, task_id=task.id, status="running",
                   tool_calls=[], started_at=_now())
    db.add(run)
    db.flush()
    audit.record(db, org_id=ctx.org_id, actor_type="user", actor_id=ctx.user_id, action="agent.run_started",
                 entity_type="task", entity_id=task.id, details={"run_id": run.id, "agent_id": agent.id, "agent": agent.name})
    db.commit()
    return task, agent, run


def _log_ai_step(run: AgentRun, provenance: dict[str, Any], summary: str) -> None:
    calls = list(run.tool_calls or [])
    calls.append({
        "seq": len(calls) + 1, "type": "ai", "tool": "generate_work_product", "args": {},
        "status": "ok", "detail": provenance["label"], "output": {"summary": summary, **provenance},
        "at": _now().isoformat(),
    })
    run.tool_calls = calls


def _work(db: Session, ctx: RequestContext, ai: AIService, registry: ToolRegistry,
          task: Task, agent: AIAgent, run: AgentRun) -> None:
    tc = ToolContext(db=db, org_id=ctx.org_id, agent=agent, task=task, run=run)

    context = _require(registry.call(tc, "read_task_context")).output
    # Learn from earlier accepted work: search the organization's lessons by title and skills.
    memory = registry.call(tc, "search_memory", {"query": " ".join([task.title, *task.required_skills])})  # optional
    lessons = memory.output.get("results", []) if memory.ok else []

    product, provenance = generate_work_product(ai, {
        **context,
        "lessons": lessons,
        "agent": {"name": agent.name, "capabilities": list(agent.capabilities), "allowed_tools": list(agent.allowed_tools)},
    })
    _log_ai_step(run, provenance, product.summary)

    _require(registry.call(tc, "save_task_artifact", {"kind": product.kind, "content": product.content}))
    for action in product.requested_actions:  # allowed, denied or sent for approval by the registry
        registry.call(tc, action.tool, action.args)
    _require(registry.call(tc, "update_task_status", {"status": "review"}))

    waiting = any(c.get("status") == "approval_required" for c in run.tool_calls)
    run.status = "blocked" if waiting else "succeeded"
    run.finished_at = _now()
    audit.record(db, org_id=ctx.org_id, actor_type="agent", actor_id=agent.id, action="agent.run_finished",
                 entity_type="task", entity_id=task.id,
                 details={"run_id": run.id, "status": run.status, "steps": len(run.tool_calls), **provenance})
    db.commit()


def run_agent_task(db: Session, ctx: RequestContext, ai: AIService, task_id: int,
                   registry: Optional[ToolRegistry] = None) -> AgentRun:
    """Run the agent assigned to `task_id`. Returns the recorded run (succeeded, blocked or failed)."""
    registry = registry or REGISTRY
    task, agent, run = _start(db, ctx, task_id)
    run_id, task_pk, agent_id = run.id, task.id, agent.id
    try:
        _work(db, ctx, ai, registry, task, agent, run)
    except Exception as exc:  # noqa: BLE001 - every failure must be recorded, not lost
        steps = [{**step, "undone": True} for step in (run.tool_calls or [])]
        db.rollback()  # undo the artifact, status change, approval requests and audit rows of this run
        run, task = db.get(AgentRun, run_id), db.get(Task, task_pk)
        run.status = "failed"
        run.error = f"{type(exc).__name__}: {exc}"[:500]
        run.tool_calls = steps
        run.finished_at = _now()
        task.status = "todo"  # release the claim so the task can be run again
        audit.record(db, org_id=ctx.org_id, actor_type="agent", actor_id=agent_id, action="agent.run_failed",
                     entity_type="task", entity_id=task_pk, details={"run_id": run_id, "error": run.error})
        db.commit()
    return db.get(AgentRun, run_id)
