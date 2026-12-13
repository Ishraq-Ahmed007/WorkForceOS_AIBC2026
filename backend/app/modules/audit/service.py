"""Audit log: record entries (append-only) and read them back for managers.

Entries are never edited or deleted through the application. Reading is
organization-scoped in the query itself and is for managers only (entries can
contain ratings and evaluation scores).
"""
from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel
from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from app.modules.audit.models import AuditLog
from app.modules.audit.visibility import AREAS, area_of


def record(
    db: Session,
    *,
    org_id: int,
    action: str,
    entity_type: str,
    entity_id: Optional[int] = None,
    actor_type: str = "system",
    actor_id: Optional[int] = None,
    details: Optional[dict[str, Any]] = None,
) -> AuditLog:
    """Add an audit entry to the current transaction (the caller commits)."""
    entry = AuditLog(
        org_id=org_id,
        actor_type=actor_type,
        actor_id=actor_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details or {},
    )
    db.add(entry)
    return entry


# ---------------------------------------------------------------------- read
class AuditEntryOut(BaseModel):
    id: int
    created_at: datetime
    area: str
    action: str
    actor_type: str  # user | agent | system
    actor_id: Optional[int]
    actor_name: str
    entity_type: str
    entity_id: Optional[int]
    entity_label: Optional[str]
    link: Optional[str]  # where to see it in the app
    description: str
    details: dict[str, Any]


class AuditPage(BaseModel):
    entries: list[AuditEntryOut]
    total: int
    limit: int
    offset: int


class AuditFilters(BaseModel):
    area: Optional[str] = None
    actor_type: Optional[str] = None
    project_id: Optional[int] = None
    entity_type: Optional[str] = None
    entity_id: Optional[int] = None
    created_from: Optional[datetime] = None
    created_to: Optional[datetime] = None
    q: Optional[str] = None


class AuditNames:
    """Names of everything in ONE organization, for readable descriptions."""

    def __init__(self, db: Session, org_id: int):
        from app.modules.agents.models import AIAgent
        from app.modules.employees.models import Employee
        from app.modules.memory.models import MemoryItem
        from app.modules.orgs.models import User
        from app.modules.projects.models import Project
        from app.modules.tasks.models import Task

        def rows(model, *cols):
            return db.execute(select(model.id, *cols).where(model.org_id == org_id)).all()

        self.users = {i: n for i, n in rows(User, User.name)}
        self.agents = {i: n for i, n in rows(AIAgent, AIAgent.name)}
        self.employees = {i: n for i, n in rows(Employee, Employee.name)}
        self.projects = {i: t for i, t in rows(Project, Project.title)}
        self.tasks = {i: (t, p) for i, t, p in rows(Task, Task.title, Task.project_id)}
        self.lessons = {i: t for i, t in rows(MemoryItem, MemoryItem.title)}
        from app.modules.workspaces.models import Role

        self.roles = {i: n for i, n in rows(Role, Role.name)}

    def actor(self, e: AuditLog) -> str:
        if e.actor_type == "user":
            return self.users.get(e.actor_id, "A user")
        if e.actor_type == "agent":
            return self.agents.get(e.actor_id, "An AI agent")
        return "System"

    def entity(self, e: AuditLog) -> tuple[Optional[str], Optional[str]]:
        if e.entity_type == "project" and e.entity_id in self.projects:
            return self.projects[e.entity_id], f"/projects/{e.entity_id}"
        if e.entity_type == "task" and e.entity_id in self.tasks:
            title, project_id = self.tasks[e.entity_id]
            return title, f"/projects/{project_id}"
        if e.entity_type == "memory" and e.entity_id in self.lessons:
            return self.lessons[e.entity_id], f"/memory?lesson={e.entity_id}"
        if e.entity_type == "organization":
            return "the workspace", None
        if e.entity_type == "member" and e.entity_id in self.users:
            return self.users[e.entity_id], "/settings/members"
        if e.entity_type == "role" and e.entity_id in self.roles:
            return self.roles[e.entity_id], "/settings/roles"
        return None, None

    def assignee(self, kind: Optional[str], ident: Optional[int]) -> str:
        if kind == "agent":
            return f"{self.agents.get(ident, 'an AI agent')} (AI agent)"
        return self.employees.get(ident, "a team member")


def describe(e: AuditLog, names: AuditNames) -> str:
    """One plain sentence per entry. Unknown actions fall back to a readable form."""
    who = names.actor(e)
    label, _ = names.entity(e)
    what = f"'{label}'" if label else f"{e.entity_type} #{e.entity_id}"
    d = e.details or {}
    a = e.action
    text = {
        "seed.completed": "Demo data was loaded",
        "project.created": f"{who} created project {what}",
        "project.planned": f"Planned {what}: {d.get('task_count', '?')} tasks"
                           + (f" ({d['provenance']['label']})" if isinstance(d.get("provenance"), dict) else ""),
        "project.allocated": f"Recommended assignees for {what} ({d.get('method', 'scoring')})",
        "project.completed": f"Project {what} was completed: every task accepted",
        "approval.requested": f"Assignments for {what} are waiting for a manager's approval",
        "approval.approved": f"{who} approved {d.get('assigned', '?')} assignments for {what}"
                             + (f", {d['overrides']} overridden" if d.get("overrides") else ""),
        "approval.rejected": f"{who} rejected the recommendations for {what}"
                             + (f": \"{d['reason']}\"" if d.get("reason") else ""),
        "task.assigned": f"{who} assigned {what} to {names.assignee(d.get('assignee_type'), d.get('assignee_id'))}"
                         + (" (override)" if d.get("source") == "override" else ""),
        "task.started": f"{who} started {what}" + (" on the assignee's behalf" if d.get("on_behalf_of_employee_id") else ""),
        "task.submitted": f"{who} submitted {what} for review" + (" on the assignee's behalf" if d.get("on_behalf_of_employee_id") else ""),
        "task.reviewed": f"{who} {'accepted' if d.get('outcome') == 'accepted' else 'sent back'} {what}"
                         + (f" (rating {d['rating']}/5)" if d.get("rating") else ""),
        "agent.run_started": f"{who} started {d.get('agent', 'an AI agent')} on {what}",
        "agent.run_finished": f"{who} finished {what} ({d.get('status', 'done')})",
        "agent.run_failed": f"{who} failed on {what}; its changes were undone",
        "agent.tool_ok": f"{who} used {d.get('tool', 'a tool')} on {what}",
        "agent.tool_denied": f"{who} was denied {d.get('tool', 'a tool')} on {what}",
        "agent.tool_error": f"{who}'s call to {d.get('tool', 'a tool')} on {what} was refused",
        "agent.tool_approval_required": f"{who} asked to use the sensitive tool {d.get('tool', '')} on {what}; not executed",
        "sensitive_tool.approved": f"{who} approved the sensitive tool request {d.get('tool', '')} on {what}",
        "sensitive_tool.rejected": f"{who} rejected the sensitive tool request {d.get('tool', '')} on {what}",
        "evaluation.generated": f"An evaluation of {what} was created"
                                + (f" ({d['overall']:.0%})" if isinstance(d.get("overall"), (int, float)) else " (insufficient evidence)"),
        "evaluation.accepted": f"{who} accepted the evaluation of {what}",
        "evaluation.adjusted": f"{who} adjusted the evaluation of {what}"
                               + (f" to {d['adjusted_overall']:.0%}" if isinstance(d.get("adjusted_overall"), (int, float)) else ""),
        "evaluation.dismissed": f"{who} dismissed the evaluation of {what}",
        "memory.lesson_created": f"A lesson was saved from {what}"
                                 + (f" ({d['redactions']} item(s) redacted)" if d.get("redactions") else ""),
        "memory.lesson_archived": f"{who} archived lesson {what}" + (f": \"{d['reason']}\"" if d.get("reason") else ""),
        "memory.lesson_restored": f"{who} restored lesson {what}" + (f": \"{d['reason']}\"" if d.get("reason") else ""),
        "workspace.created": f"{who} created the workspace \"{d.get('name', '')}\"",
        "workspace.renamed": f"{who} renamed the workspace from \"{d.get('before', '')}\" to \"{d.get('after', '')}\"",
        "member.joined": f"{who} joined the workspace with invite key …{d.get('hint', '')}"
                         + (f" as {', '.join(d['roles'])}" if d.get("roles") else ""),
        "member.left": f"{who} left the workspace",
        "member.removed": f"{who} removed {d.get('name', 'a member')} from the workspace",
        "member.roles_changed": f"{who} changed the roles of {names.users.get(e.entity_id, 'a member')} to "
                                + (", ".join(d.get("after") or []) or "no roles"),
        "invite.created": f"{who} created invite key …{d.get('hint', '')}"
                          + (f" ({d['note']})" if d.get("note") else ""),
        "invite.revoked": f"{who} revoked invite key …{d.get('hint', '')}",
        "role.created": f"{who} created the role \"{d.get('name', '')}\"",
        "role.updated": f"{who} changed the role {names.roles.get(e.entity_id, '#' + str(e.entity_id))}",
        "role.deleted": f"{who} deleted the role \"{d.get('name', '')}\"",
        "plan.licence_redeemed": f"{who} switched the workspace to the {str(d.get('plan', '')).title()} plan "
                                 f"for {d.get('months', '?')} month(s)",
    }.get(a)
    return text or f"{who}: {a.replace('.', ' ').replace('_', ' ')} on {what}"


def list_entries(db: Session, org_id: int, filters: AuditFilters, limit: int, offset: int) -> AuditPage:
    from app.modules.tasks.models import Task

    stmt = select(AuditLog).where(AuditLog.org_id == org_id)  # organization isolation, in the query itself
    if filters.area:
        prefixes = AREAS.get(filters.area)
        if prefixes is None:
            return AuditPage(entries=[], total=0, limit=limit, offset=offset)
        stmt = stmt.where(or_(*[AuditLog.action.startswith(p) for p in prefixes]))
    if filters.actor_type:
        stmt = stmt.where(AuditLog.actor_type == filters.actor_type)
    if filters.entity_type:
        stmt = stmt.where(AuditLog.entity_type == filters.entity_type)
    if filters.entity_id is not None:
        stmt = stmt.where(AuditLog.entity_id == filters.entity_id)
    if filters.project_id is not None:
        task_ids = select(Task.id).where(Task.org_id == org_id, Task.project_id == filters.project_id)
        stmt = stmt.where(or_(and_(AuditLog.entity_type == "project", AuditLog.entity_id == filters.project_id),
                              and_(AuditLog.entity_type == "task", AuditLog.entity_id.in_(task_ids))))
    if filters.created_from:
        stmt = stmt.where(AuditLog.created_at >= filters.created_from)
    if filters.created_to:
        stmt = stmt.where(AuditLog.created_at <= filters.created_to)
    rows = db.scalars(stmt.order_by(AuditLog.id.desc())).all()

    names = AuditNames(db, org_id)
    entries = []
    for e in rows:
        label, link = names.entity(e)
        entries.append(AuditEntryOut(
            id=e.id, created_at=e.created_at, area=area_of(e.action), action=e.action,
            actor_type=e.actor_type, actor_id=e.actor_id, actor_name=names.actor(e),
            entity_type=e.entity_type, entity_id=e.entity_id, entity_label=label, link=link,
            description=describe(e, names), details=e.details or {}))
    if filters.q and filters.q.strip():  # text search over the readable description and the action name
        needle = filters.q.strip().lower()
        entries = [x for x in entries if needle in x.description.lower() or needle in x.action]
    return AuditPage(entries=entries[offset:offset + limit], total=len(entries), limit=limit, offset=offset)
