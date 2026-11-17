"""The built-in agent tools. Each one only works on the run's own task and organization.

None of these tools executes code, runs a shell command or performs a real
deployment. Agents can read context, search memory, save TEXT and move their
task to "in_progress" or "review". Marking a task done always needs a human.
"""
from typing import Any

from sqlalchemy import select

from app.ai.tools.registry import Tool, ToolContext, ToolError, ToolRegistry
from app.modules.memory.lessons import takeaways
from app.modules.memory.search import DEFAULT_SEARCH, MemoryFilters
from app.modules.projects.models import Project
from app.modules.tasks.models import Task, TaskArtifact, TaskReview

ARTIFACT_KINDS = ("spec", "test_plan", "doc")
AGENT_SETTABLE_STATUSES = ("in_progress", "review")
MAX_ARTIFACT_CHARS = 20_000


def read_task_context(tc: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Read the agent's own task, its project goal and the titles of sibling tasks."""
    db, task = tc.db, tc.task
    project = db.scalar(select(Project).where(Project.id == task.project_id, Project.org_id == tc.org_id))
    siblings = db.scalars(
        select(Task.title).where(Task.org_id == tc.org_id, Task.project_id == task.project_id, Task.id != task.id)
        .order_by(Task.id)
    ).all()
    feedback = db.scalars(  # what a reviewer asked to change when sending this task back
        select(TaskReview.comment).where(TaskReview.org_id == tc.org_id, TaskReview.task_id == task.id,
                                         TaskReview.outcome == "rework").order_by(TaskReview.id)
    ).all()
    return {
        "task": {"title": task.title, "description": task.description, "required_skills": list(task.required_skills),
                 "estimated_hours": task.estimated_hours, "priority": task.priority},
        "project": {"title": project.title if project else "", "goal_text": project.goal_text if project else ""},
        "other_tasks": list(siblings),
        "rework_feedback": [c for c in feedback if c],
    }


def search_memory(tc: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Ranked search in the ORGANIZATION'S lessons from accepted work (archived lessons excluded).

    The organization comes from the run, never from the arguments, so an agent
    can't read another organization's memory. Returns the top 3 with their source.
    """
    query = str(args.get("query", ""))[:300]
    result = DEFAULT_SEARCH.search(tc.db, tc.org_id, query, MemoryFilters(), limit=3) if query.strip() else None
    if result is None or not result.hits:
        return {"results": [], "message": result.message if result else "No query given"}
    return {"results": [{
        "memory_id": h.item.id, "title": h.item.title, "takeaways": takeaways(h.item.content),
        "source_task": h.task_title, "source_project": h.project_title,
        "matched_terms": h.matched_terms, "score": h.score,
    } for h in result.hits]}


def save_task_artifact(tc: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Save a text document (spec, test plan or doc) on the agent's own task. Text only; never executed."""
    kind, content = args.get("kind"), args.get("content")
    if kind not in ARTIFACT_KINDS:
        raise ToolError(f"kind must be one of: {', '.join(ARTIFACT_KINDS)}")
    if not isinstance(content, str) or not 20 <= len(content.strip()) <= MAX_ARTIFACT_CHARS:
        raise ToolError(f"content must be text of 20 to {MAX_ARTIFACT_CHARS} characters")
    artifact = TaskArtifact(org_id=tc.org_id, task_id=tc.task.id, produced_by_type="agent",
                            produced_by_id=tc.agent.id, kind=kind, content=content.strip())
    tc.db.add(artifact)
    tc.db.flush()
    return {"artifact_id": artifact.id, "kind": kind, "characters": len(artifact.content)}


def update_task_status(tc: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """Move the agent's own task to in_progress or review."""
    status = args.get("status")
    if status not in AGENT_SETTABLE_STATUSES:
        raise ToolError("Agents may only set their task to 'in_progress' or 'review'. "
                        "Marking a task done needs a human reviewer.")
    tc.task.status = status
    return {"status": status}


def request_deployment(tc: ToolContext, args: dict[str, Any]) -> dict[str, Any]:
    """SENSITIVE. The registry never calls this: it creates an approval request instead."""
    raise RuntimeError("request_deployment must never execute: WorkforceOS performs no real deployments")


def build_default_registry() -> ToolRegistry:
    registry = ToolRegistry()
    registry.register(Tool("read_task_context", "Read the assigned task and its project goal", read_task_context))
    registry.register(Tool("search_memory", "Search the organization's lessons learned", search_memory))
    registry.register(Tool("save_task_artifact", "Save a text document on the assigned task", save_task_artifact))
    registry.register(Tool("update_task_status", "Move the assigned task to in_progress or review", update_task_status))
    registry.register(Tool("request_deployment", "Ask for a deployment (always needs human approval)",
                           request_deployment, is_sensitive=True))
    return registry


REGISTRY = build_default_registry()
