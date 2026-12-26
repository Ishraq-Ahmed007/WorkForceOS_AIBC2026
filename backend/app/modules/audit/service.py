"""Audit log: record entries (append-only) and read them back for managers.

Entries are never edited or deleted through the application. Reading is
workspace-scoped in the query itself and needs audit.view (entries can contain
review ratings and matching scores).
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
    actor_type: str  # user | system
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
        from app.modules.employees.models import Employee
        from app.modules.memory.models import MemoryItem
        from app.modules.orgs.models import User
        from app.modules.projects.models import Project
        from app.modules.promisedesk.models import Client, ClientRequest, Commitment
        from app.modules.tasks.models import Task

        def rows(model, *cols):
            return db.execute(select(model.id, *cols).where(model.org_id == org_id)).all()

        self.users = {i: n for i, n in rows(User, User.name)}
        self.employees = {i: n for i, n in rows(Employee, Employee.name)}
        self.projects = {i: t for i, t in rows(Project, Project.title)}
        self.tasks = {i: (t, p) for i, t, p in rows(Task, Task.title, Task.project_id)}
        self.lessons = {i: t for i, t in rows(MemoryItem, MemoryItem.title)}
        self.clients = {i: n for i, n in rows(Client, Client.name)}
        self.requests = {i: (s or b[:60]) for i, s, b in rows(ClientRequest, ClientRequest.subject,
                                                              ClientRequest.body)}
        self.commitments = {i: t for i, t in rows(Commitment, Commitment.title)}
        from app.modules.workspaces.models import Role

        self.roles = {i: n for i, n in rows(Role, Role.name)}

    def actor(self, e: AuditLog) -> str:
        if e.actor_type == "user":
            return self.users.get(e.actor_id, "A user")
        return "System"

    def entity(self, e: AuditLog) -> tuple[Optional[str], Optional[str]]:
        if e.entity_type == "project" and e.entity_id in self.projects:
            return self.projects[e.entity_id], f"/projects/{e.entity_id}"
        if e.entity_type == "task" and e.entity_id in self.tasks:
            title, project_id = self.tasks[e.entity_id]
            return title, f"/projects/{project_id}"
        if e.entity_type == "memory" and e.entity_id in self.lessons:
            return self.lessons[e.entity_id], f"/memory?lesson={e.entity_id}"
        if e.entity_type == "promisedesk_client" and e.entity_id in self.clients:
            return self.clients[e.entity_id], None
        if e.entity_type == "promisedesk_request" and e.entity_id in self.requests:
            return self.requests[e.entity_id], None
        if e.entity_type == "promisedesk_commitment" and e.entity_id in self.commitments:
            return self.commitments[e.entity_id], None
        if e.entity_type in ("agent_run", "action_card"):
            return f"{e.entity_type.replace('_', ' ')} #{e.entity_id}", None
        if e.entity_type == "organization":
            return "the workspace", None
        if e.entity_type == "employee" and e.entity_id in self.employees:
            return self.employees[e.entity_id], f"/employees/{e.entity_id}"
        if e.entity_type == "member" and e.entity_id in self.users:
            return self.users[e.entity_id], "/settings/members"
        if e.entity_type == "role" and e.entity_id in self.roles:
            return self.roles[e.entity_id], "/settings/roles"
        return None, None

    def person(self, ident: Optional[int]) -> str:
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
        "promise.client_created": f"{who} added client {what}",
        "promise.request_received": f"{who} saved a client message for {d.get('client', 'a client')} "
                                    f"({d.get('source', 'manual')})",
        "promise.commitment_extracted": f"A commitment {what} was extracted from a client message",
        "promise.date_agreed": f"{who} agreed to {d.get('agreed', 'a date')} for {what}",
        "promise.change_received": f"{who} saved a client change for {what}: it would move {d.get('promises', '?')} promise(s)",
        "promise.date_changed": f"{who} moved {what} from {d.get('from', '?')} to {d.get('to', '?')}",
        "promise.change_rejected": f"{who} rejected a client change for {what}",
        "promise.commitment_declined": f"{who} declined {what}: {d.get('reason', '')}",
        "promise.mail_synced": f"{who} checked the connected inbox: {d.get('created', '?')} new message(s), "
                               f"{d.get('duplicates', '?')} already saved",
        "agent.run_started": f"{who} started an agent run ({d.get('trigger', '?')}, "
                             f"{d.get('playbook') or 'direct specialist'})",
        "agent.run_limited": f"An agent run stopped at {d.get('steps', '?')} tool steps",
        "agent.run_finished": f"An agent run finished ({d.get('status', '?')}, "
                              f"{len(d.get('cards') or [])} card(s))",
        "card.proposed": f"{who} proposed a card: {d.get('summary', '')}",
        "card.confirmed": f"{who} confirmed a card: {d.get('summary', '')}",
        "card.rejected": f"{who} rejected a card: {d.get('reason', '')}",
        "card.applied": f"{who} applied a card once: {d.get('summary', '')}",
        "card.expired": "An action card expired before anyone confirmed it",
        "card.failed": f"An action card could not be applied: {d.get('reason', '')}",
        "project.created": f"{who} created project {what}",
        "project.allocated": f"Suggested people for the open tasks of {what}",
        "project.completed": f"Project {what} was completed: every task accepted",
        "task.created": f"{who} added the task {what}",
        "task.assigned": f"{who} assigned {what} to {names.person(d.get('employee_id', d.get('assignee_id')))}"
                         + (" (not the top suggestion)" if d.get("source") == "override" else ""),
        "task.started": f"{who} started {what}" + (" on the assignee's behalf" if d.get("on_behalf_of_employee_id") else ""),
        "task.submitted": f"{who} submitted {what} for review" + (" on the assignee's behalf" if d.get("on_behalf_of_employee_id") else ""),
        "task.reviewed": f"{who} {'accepted' if d.get('outcome') == 'accepted' else 'sent back'} {what}"
                         + (f" (rating {d['rating']}/5)" if d.get("rating") else ""),
        "memory.lesson_created": f"A lesson was saved from {what}"
                                 + (f" ({d['redactions']} item(s) redacted)" if d.get("redactions") else ""),
        "memory.lesson_archived": f"{who} archived lesson {what}" + (f": \"{d['reason']}\"" if d.get("reason") else ""),
        "memory.lesson_restored": f"{who} restored lesson {what}" + (f": \"{d['reason']}\"" if d.get("reason") else ""),
        "workspace.created": f"{who} created the workspace \"{d.get('name', '')}\"",
        "workspace.renamed": f"{who} renamed the workspace from \"{d.get('before', '')}\" to \"{d.get('after', '')}\"",
        "member.joined": f"{who} joined the workspace with invite key …{d.get('hint', '')}"
                         + (f" as {', '.join(d['roles'])}" if d.get("roles") else ""),
        "member.profile_updated": f"{who} updated the work profile of {d.get('name', 'a member')}",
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
