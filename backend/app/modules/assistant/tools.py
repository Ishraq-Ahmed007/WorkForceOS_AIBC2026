"""The one tool registry.

Four kinds exist: read, compute, propose and commit. Only the Executor can call
the single commit tool, apply_card. Models, specialists and MCP clients receive
tools through `for_actor`, which never includes a commit tool.
"""
from dataclasses import dataclass
from typing import Any, Callable

from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core import permissions as P
from app.core.scoping import get_scoped_or_404, scoped_select
from app.deps import RequestContext
from app.modules.assistant import service
from app.modules.assistant.schemas import (
    ApplyCardIn,
    ApplyCardOut,
    CapacityIn,
    CapacityOut,
    ProposeAssignmentIn,
    ProposeAssignmentOut,
    ReadTaskIn,
    TaskSnapshotOut,
    TOOL_KINDS,
)
from app.modules.employees.models import Employee
from app.modules.tasks.models import Task

AXIS = "axis"
MCP = "mcp"
SPECIALISTS = ("promisedesk", "matching", "changerelay", "handover", "memory")
ALL_MODEL_ACTORS = (AXIS, MCP, *SPECIALISTS)


class ToolForbidden(PermissionError):
    """This actor or this person may not use the tool."""


@dataclass(frozen=True)
class ToolSpec:
    name: str
    kind: str
    description: str
    input_schema: type[BaseModel]
    output_schema: type[BaseModel]
    permission: str
    specialists: frozenset[str]
    handler: Callable[..., dict[str, Any]]

    def __post_init__(self) -> None:
        if self.kind not in TOOL_KINDS:
            raise ValueError(f"Unknown tool kind {self.kind!r}")


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._tools:
            raise ValueError(f"Tool {spec.name!r} is already registered")
        self._tools[spec.name] = spec

    def get(self, name: str) -> ToolSpec:
        spec = self._tools.get(name)
        if spec is None:
            raise KeyError(f"Unknown tool {name!r}")
        return spec

    def all(self) -> list[ToolSpec]:
        return list(self._tools.values())

    def for_actor(self, actor: str) -> list[ToolSpec]:
        """Tools a model, specialist or MCP client may reach. Commits are never here."""
        return [spec for spec in self._tools.values()
                if actor in spec.specialists and spec.kind != "commit"]

    def commit_tools(self) -> list[ToolSpec]:
        return [spec for spec in self._tools.values() if spec.kind == "commit"]


def _read_task(db: Session, ctx: RequestContext, inp: ReadTaskIn) -> dict[str, Any]:
    task = get_scoped_or_404(db, Task, inp.task_id, ctx)  # other workspaces get 404
    return {"id": task.id, "title": task.title, "status": task.status,
            "required_skills": task.required_skills or [], "estimated_hours": task.estimated_hours}


def _compute_capacity(db: Session, ctx: RequestContext, inp: CapacityIn) -> dict[str, Any]:
    """Numbers come from the database, never from a model's text or RAG."""
    person = get_scoped_or_404(db, Employee, inp.employee_id, ctx)
    open_hours = db.scalar(select(func.coalesce(func.sum(Task.estimated_hours), 0.0)).where(
        Task.org_id == ctx.org_id, Task.assignee_id == person.id, Task.status != "done")) or 0.0
    free = person.weekly_capacity_hours - open_hours - inp.extra_hours
    return {"employee_id": person.id, "name": person.name, "availability": person.availability,
            "weekly_capacity_hours": person.weekly_capacity_hours, "open_hours": round(float(open_hours), 2),
            "free_hours": round(float(free), 2), "within_capacity": free >= 0}


def _propose_assignment(db: Session, ctx: RequestContext, inp: ProposeAssignmentIn) -> dict[str, Any]:
    # Validate the referenced records inside the caller's workspace before storing the card.
    get_scoped_or_404(db, Task, inp.task_id, ctx)
    get_scoped_or_404(db, Employee, inp.employee_id, ctx)
    card = service.propose_card(
        db, ctx, run_id=inp.run_id, kind="task.assign",
        payload={"task_id": inp.task_id, "employee_id": inp.employee_id, "reason": inp.reason},
        summary=inp.summary, citations=inp.citations, proposed_by=AXIS,
        idempotency_key=inp.idempotency_key,
    )
    return {"card_id": card.id, "status": card.status, "summary": card.summary, "expires_at": card.expires_at}


def _apply_card(db: Session, ctx: RequestContext, inp: ApplyCardIn) -> dict[str, Any]:
    from app.modules.assistant.executor import apply_card

    result = apply_card(db, ctx, inp.card_id)
    return {"card_id": result.card_id, "status": result.status, "changed": result.changed,
            "message": result.message}


_REGISTRY = ToolRegistry()
_REGISTRY.register(ToolSpec(
    name="read_task", kind="read", description="Read one task of the caller's workspace.",
    input_schema=ReadTaskIn, output_schema=TaskSnapshotOut, permission="",
    specialists=frozenset((AXIS, MCP, *SPECIALISTS)), handler=_read_task,
))
_REGISTRY.register(ToolSpec(
    name="compute_capacity", kind="compute",
    description="Compute free hours from the database for a person of the caller's workspace.",
    input_schema=CapacityIn, output_schema=CapacityOut, permission="",
    specialists=frozenset((AXIS, MCP, "promisedesk", "matching", "handover")), handler=_compute_capacity,
))
_REGISTRY.register(ToolSpec(
    name="propose_task_assignment", kind="propose",
    description="Store an assignment card for a person to confirm. Nothing is assigned here.",
    input_schema=ProposeAssignmentIn, output_schema=ProposeAssignmentOut, permission=P.PROJECTS_MANAGE,
    specialists=frozenset((AXIS, MCP, "matching")), handler=_propose_assignment,
))
_REGISTRY.register(ToolSpec(
    name="apply_card", kind="commit",
    description="The Executor only: apply a confirmed card after rechecking the current state.",
    input_schema=ApplyCardIn, output_schema=ApplyCardOut, permission="",
    specialists=frozenset(), handler=_apply_card,
))


def registry() -> ToolRegistry:
    return _REGISTRY


def execute(db: Session, ctx: RequestContext, name: str, actor: str, raw_input: dict) -> BaseModel:
    """The only entry point for a tool call by a model, specialist or MCP client."""
    spec = registry().get(name)
    if spec.kind == "commit":
        raise ToolForbidden("Only the Executor can save changes.")
    if actor not in spec.specialists:
        raise ToolForbidden(f"{actor!r} may not use the tool {name!r}.")
    if spec.permission and not ctx.can(spec.permission):
        raise ToolForbidden("You don't have permission for this tool "
                            f"({P.CATALOG.get(spec.permission, spec.permission).lower()}).")
    values = spec.input_schema.model_validate(raw_input)
    return spec.output_schema.model_validate(spec.handler(db, ctx, values))


def executor_commit_tool() -> ToolSpec:
    """The Executor's sole write path. It is not reachable through `execute`."""
    commits = registry().commit_tools()
    if len(commits) != 1 or commits[0].name != "apply_card":
        raise RuntimeError("There must be exactly one commit tool, apply_card")
    return commits[0]
