"""Tool registry: the ONLY way an AI agent can act.

Every call goes through `ToolRegistry.call()`, which enforces, in this order:

  1. The tool exists. Unknown names are denied.
  2. The agent's `allowed_tools` list contains it. Otherwise the call is denied.
  3. The run is bound to ONE task in the agent's own organization. Tools receive
     no way to name another task, project or organization.
  4. Sensitive tools NEVER execute. They create a pending ApprovalRequest for a
     human and report "approval_required".

Tools are fixed Python functions written by us. Agents never execute generated
code, shell commands or SQL. Every call (allowed, denied, waiting for approval
or failed) is appended to `AgentRun.tool_calls` and written to the audit log.
"""
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any, Callable, Literal

from sqlalchemy.orm import Session

from app.modules.agents.models import AgentRun, AIAgent
from app.modules.approvals.models import ApprovalRequest
from app.modules.audit import service as audit
from app.modules.tasks.models import Task

SENSITIVE_KIND = "sensitive_tool"
CallStatus = Literal["ok", "denied", "approval_required", "error"]


class ToolError(ValueError):
    """The tool refused its arguments (for example an invalid status)."""


@dataclass
class ToolContext:
    """What a tool may touch: one run, one task, one agent, one organization."""

    db: Session
    org_id: int
    agent: AIAgent
    task: Task
    run: AgentRun


@dataclass(frozen=True)
class Tool:
    name: str
    description: str
    handler: Callable[[ToolContext, dict[str, Any]], dict[str, Any]]
    is_sensitive: bool = False


@dataclass
class ToolCallResult:
    tool: str
    status: CallStatus
    detail: str = ""
    output: dict[str, Any] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return self.status == "ok"


def brief(value: Any, limit: int = 160) -> Any:
    """Shorten a value for logs (model output is untrusted and may be long)."""
    if isinstance(value, str):
        return value if len(value) <= limit else f"{value[:limit]}… ({len(value)} characters)"
    if isinstance(value, dict):
        return {str(k)[:40]: brief(v, limit) for k, v in list(value.items())[:8]}
    if isinstance(value, (list, tuple)):
        return [brief(v, limit) for v in list(value)[:8]]
    if isinstance(value, (int, float, bool)) or value is None:
        return value
    return str(value)[:limit]


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Tool] = {}

    def register(self, tool: Tool) -> None:
        self._tools[tool.name] = tool

    def get(self, name: str) -> Tool | None:
        return self._tools.get(name)

    def describe(self) -> list[dict[str, Any]]:
        return [{"name": t.name, "description": t.description, "is_sensitive": t.is_sensitive}
                for t in sorted(self._tools.values(), key=lambda t: t.name)]

    def call(self, tc: ToolContext, name: str, args: dict[str, Any] | None = None) -> ToolCallResult:
        args = dict(args or {})
        tool = self._tools.get(name)
        if tool is None:
            return self._log(tc, name, args, "denied", "Unknown tool")
        if name not in (tc.agent.allowed_tools or []):
            return self._log(tc, name, args, "denied", f"{tc.agent.name} is not permitted to use this tool")
        if not (tc.agent.org_id == tc.task.org_id == tc.run.org_id == tc.org_id):
            return self._log(tc, name, args, "denied", "Organization mismatch")

        if tool.is_sensitive:
            request = ApprovalRequest(
                org_id=tc.org_id, kind=SENSITIVE_KIND, ref_type="agent_run", ref_id=tc.run.id, status="pending",
                payload={
                    "tool": name, "args": brief(args),
                    "agent_id": tc.agent.id, "agent_name": tc.agent.name,
                    "task_id": tc.task.id, "task_title": tc.task.title, "project_id": tc.task.project_id,
                    "requested_at": datetime.now(timezone.utc).isoformat(),
                },
            )
            tc.db.add(request)
            tc.db.flush()
            return self._log(tc, name, args, "approval_required",
                             "Sensitive tool: NOT executed. Waiting for a human decision.",
                             {"approval_id": request.id})

        try:
            output = tool.handler(tc, args)
        except ToolError as exc:
            return self._log(tc, name, args, "error", str(exc))
        return self._log(tc, name, args, "ok", "", output)

    def _log(self, tc: ToolContext, name: str, args: dict[str, Any], status: CallStatus,
             detail: str, output: dict[str, Any] | None = None) -> ToolCallResult:
        calls = list(tc.run.tool_calls or [])
        calls.append({
            "seq": len(calls) + 1, "type": "tool", "tool": name[:60], "args": brief(args),
            "status": status, "detail": detail, "output": brief(output or {}),
            "at": datetime.now(timezone.utc).isoformat(),
        })
        tc.run.tool_calls = calls  # reassign so the JSON column is saved
        audit.record(
            tc.db, org_id=tc.org_id, actor_type="agent", actor_id=tc.agent.id,
            action=f"agent.tool_{status}", entity_type="task", entity_id=tc.task.id,
            details={"run_id": tc.run.id, "tool": name[:60], "detail": detail},
        )
        return ToolCallResult(tool=name, status=status, detail=detail, output=output or {})
