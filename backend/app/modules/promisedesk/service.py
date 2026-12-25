"""PromiseDesk service: store client messages, extract and confirm commitments."""
from datetime import date, datetime, timedelta
from typing import Literal

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.scoping import get_scoped_or_404, scoped_select
from app.db import as_utc, utcnow
from app.deps import RequestContext
from app.modules.allocation.service import run_allocation
from app.modules.audit import service as audit
from app.modules.employees.models import Skill
from app.modules.memory.redaction import redact
from app.modules.plans.service import check_can_add_project, try_consume_ai
from app.modules.promisedesk import extraction, feasibility, imap
from app.modules.promisedesk.models import Client, ClientRequest, Commitment
from app.modules.promisedesk.schemas import (
    ClientOut,
    CommitmentOut,
    RequestOut,
    SyncOut,
)
from app.modules.projects import service as projects
from app.modules.projects.models import Project
from app.modules.projects.schemas import ProjectCreate, TaskCreate


class PromiseConflict(RuntimeError):
    """A record is in a state that doesn't allow this action (409)."""


class PromiseInvalid(ValueError):
    """The request can't be applied as submitted (422)."""


def _clean(text: str) -> str:
    return redact(text.strip())[0][:500]


def create_client(db: Session, ctx: RequestContext, *, name: str, contact_email: str | None,
                  notes: str = "") -> ClientOut:
    email = (contact_email or "").strip().lower() or None
    if email:
        existing = db.scalar(scoped_select(Client, ctx).where(Client.contact_email == email))
        if existing is not None:
            raise PromiseConflict("A client with this email already exists in your workspace.")
    client = Client(org_id=ctx.org_id, name=name.strip(), contact_email=email, notes=notes.strip())
    db.add(client)
    db.flush()
    audit.record(db, org_id=ctx.org_id, action="promise.client_created", entity_type="promisedesk_client",
                 entity_id=client.id, actor_type="user", actor_id=ctx.user_id,
                 details={"name": _clean(client.name)})
    return _client_out(client)


def _client_out(client: Client) -> ClientOut:
    return ClientOut(id=client.id, name=client.name, contact_email=client.contact_email,
                     notes=client.notes, created_at=client.created_at)


def list_clients(db: Session, ctx: RequestContext) -> list[ClientOut]:
    rows = db.scalars(scoped_select(Client, ctx).order_by(Client.name).limit(200)).all()
    return [_client_out(c) for c in rows]


def _commitment_out(item: Commitment) -> CommitmentOut:
    return CommitmentOut(
        id=item.id, request_id=item.request_id, client_id=item.client_id, title=item.title,
        source_phrase=item.source_phrase, source_start=item.source_start, source_end=item.source_end,
        requested_date=item.requested_date, feasible_date=item.feasible_date, agreed_date=item.agreed_date,
        needed_skills=item.needed_skills or [], estimated_hours=item.estimated_hours, status=item.status,
        conflict_reason=item.conflict_reason, explanation=item.explanation,
        owner_employee_id=item.owner_employee_id, task_id=item.task_id, fallback_reason=item.fallback_reason,
        created_at=item.created_at,
    )


def _request_out(db: Session, item: ClientRequest) -> RequestOut:
    client = db.get(Client, item.client_id)
    if client is not None and client.org_id != item.org_id:
        client = None
    commitments = db.scalars(select(Commitment).where(Commitment.org_id == item.org_id,
                                                     Commitment.request_id == item.id)
                             .order_by(Commitment.id)).all()
    return RequestOut(
        id=item.id, client_id=item.client_id, client_name=client.name if client else "Client",
        source=item.source, author=item.author, subject=item.subject, body=item.body,
        message_id=item.message_id, received_at=item.received_at, fallback_reason=item.fallback_reason,
        project_id=item.project_id, created_at=item.created_at, commitments=[_commitment_out(c) for c in commitments],
    )


def _skills(db: Session, ctx: RequestContext) -> list[str]:
    return list(db.scalars(select(Skill.name).where(Skill.org_id == ctx.org_id).order_by(Skill.name)).all())


def create_request(db: Session, ctx: RequestContext, *, client_id: int, body: str,
                   subject: str = "", author: str = "", received_at: datetime | None = None,
                   source: Literal["manual", "imap"] = "manual", message_id: str | None = None) -> RequestOut:
    client = get_scoped_or_404(db, Client, client_id, ctx)
    when = as_utc(received_at) or utcnow()
    fallback = ""
    allowance = try_consume_ai(db, ctx.org_id)
    if not allowance.allowed:
        fallback = allowance.message

    request = ClientRequest(org_id=ctx.org_id, client_id=client.id, source=source, author=author.strip()[:160],
                            subject=subject.strip()[:200], body=body.strip()[:20000],
                            message_id=(message_id or "").strip()[:200] or None,
                            received_at=when, fallback_reason=fallback or None)
    db.add(request)
    db.flush()

    today = when.date()
    skills = _skills(db, ctx)
    reserved: dict[int, float] = {}  # one person can't promise the same hours twice in one message
    for found in extraction.extract(request.body, skills, today=today):
        check = feasibility.check(db, ctx, list(found.needed_skills), found.estimated_hours,
                                  found.requested_date, today=today, reserved=reserved)
        if check.owner_employee_id is not None:
            reserved[check.owner_employee_id] = reserved.get(check.owner_employee_id, 0.0) + found.estimated_hours
        item = Commitment(
            org_id=ctx.org_id, request_id=request.id, client_id=client.id, title=found.title,
            source_phrase=found.source_phrase, source_start=found.source_start, source_end=found.source_end,
            requested_date=found.requested_date, feasible_date=check.feasible_date, agreed_date=None,
            needed_skills=list(found.needed_skills), estimated_hours=found.estimated_hours, status="draft",
            conflict_reason=check.conflict_reason, explanation=f"{found.explanation} {check.explanation}".strip(),
            owner_employee_id=check.owner_employee_id, fallback_reason=fallback or None,
        )
        db.add(item)
        db.flush()
        audit.record(db, org_id=ctx.org_id, action="promise.commitment_extracted", entity_type="promisedesk_commitment",
                     entity_id=item.id, actor_type="user" if source == "manual" else "system",
                     actor_id=ctx.user_id if source == "manual" else None,
                     details={"title": _clean(item.title), "requested": str(item.requested_date or ""),
                              "feasible": str(item.feasible_date or ""), "conflict": bool(item.conflict_reason)})

    audit.record(db, org_id=ctx.org_id, action="promise.request_received", entity_type="promisedesk_request",
                 entity_id=request.id, actor_type="user" if source == "manual" else "system",
                 actor_id=ctx.user_id if source == "manual" else None,
                 details={"client": _clean(client.name), "subject": _clean(request.subject), "source": source})
    return _request_out(db, request)


def list_requests(db: Session, ctx: RequestContext) -> list[RequestOut]:
    rows = db.scalars(scoped_select(ClientRequest, ctx).order_by(ClientRequest.received_at.desc()).limit(200)).all()
    return [_request_out(db, row) for row in rows]


def list_commitments(db: Session, ctx: RequestContext) -> list[CommitmentOut]:
    rows = db.scalars(scoped_select(Commitment, ctx).order_by(Commitment.id.desc()).limit(200)).all()
    return [_commitment_out(row) for row in rows]


def _decide(db: Session, ctx: RequestContext, item: Commitment, **values) -> None:
    """Move a draft on, once. A double click or a stale page gets a conflict, never a second task."""
    result = db.execute(update(Commitment).where(
        Commitment.id == item.id, Commitment.org_id == ctx.org_id, Commitment.status == "draft")
        .values(**values).execution_options(synchronize_session=False))
    db.refresh(item)
    if result.rowcount != 1:
        raise PromiseConflict(f"This commitment is already {item.status}; reload before deciding again.")


def _project_for(db: Session, ctx: RequestContext, request: ClientRequest, first_title: str) -> Project:
    """The project this message's promises are delivered in; created with the first confirmed one."""
    if request.project_id is not None:
        project = get_scoped_or_404(db, Project, request.project_id, ctx)
        if project.status == "active":
            return project
    check_can_add_project(db, ctx.org_id)  # 402 when the plan's active-project limit is reached
    client = get_scoped_or_404(db, Client, request.client_id, ctx)
    project = projects.create_project(db, ctx, ProjectCreate(
        title=f"{client.name}: {request.subject or first_title}"[:200],
        description=f"Created from a client message received {feasibility.nice(as_utc(request.received_at).date())}."))
    request.project_id = project.id
    return project


def confirm_commitment(db: Session, ctx: RequestContext, commitment_id: int, agreed_date: date) -> CommitmentOut:
    """Record the date the client accepted and create the task that delivers it.

    The task starts unassigned, with the usual suggestions: a person still chooses who does it.
    """
    item = get_scoped_or_404(db, Commitment, commitment_id, ctx)
    request = get_scoped_or_404(db, ClientRequest, item.request_id, ctx)
    if agreed_date < as_utc(request.received_at).date():
        raise PromiseInvalid("The agreed date is before the client's message arrived. Nothing was saved.")
    _decide(db, ctx, item, status="confirmed", agreed_date=agreed_date,
            confirmed_by_user_id=ctx.user_id, confirmed_at=utcnow())
    project = _project_for(db, ctx, request, item.title)
    task = projects.add_task(db, ctx, project.id, TaskCreate(
        title=item.title, description=f'The client asked: "{item.source_phrase}"',
        required_skills=item.needed_skills or [], estimated_hours=item.estimated_hours, due_date=agreed_date))
    item.task_id = task.id
    run_allocation(db, ctx, project)
    audit.record(db, org_id=ctx.org_id, action="promise.date_agreed", entity_type="promisedesk_commitment",
                 entity_id=item.id, actor_type="user", actor_id=ctx.user_id,
                 details={"title": _clean(item.title), "agreed": str(agreed_date),
                          "requested": str(item.requested_date or ""), "feasible": str(item.feasible_date or ""),
                          "task_id": task.id, "project_id": project.id})
    db.flush()
    return _commitment_out(item)


def decline_commitment(db: Session, ctx: RequestContext, commitment_id: int, reason: str) -> CommitmentOut:
    item = get_scoped_or_404(db, Commitment, commitment_id, ctx)
    _decide(db, ctx, item, status="declined", conflict_reason=f"Declined by the account manager: {_clean(reason)}")
    audit.record(db, org_id=ctx.org_id, action="promise.commitment_declined", entity_type="promisedesk_commitment",
                 entity_id=item.id, actor_type="user", actor_id=ctx.user_id,
                 details={"title": _clean(item.title), "reason": _clean(reason)})
    db.flush()
    return _commitment_out(item)


def sync_imap(db: Session, ctx: RequestContext, fetcher: imap.Fetcher | None = None) -> SyncOut:
    settings = get_settings()
    days = max(1, min(90, settings.imap_lookback_days))
    limit = max(1, min(200, settings.imap_limit))
    messages = imap.fetch_recent(settings, date.today() - timedelta(days=days), limit, fetcher=fetcher)
    created = duplicates = clients_created = 0
    fallback = ""
    for message in messages:
        email = message.author_email.lower()
        client = db.scalar(scoped_select(Client, ctx).where(Client.contact_email == email)) if email else None
        if client is None:
            client = Client(org_id=ctx.org_id, name=message.author or email.split("@")[0] or "Unknown sender",
                            contact_email=email or None, notes="Added from a synced client message")
            db.add(client)
            db.flush()
            clients_created += 1
        if message.message_id and db.scalar(scoped_select(ClientRequest, ctx).where(
                ClientRequest.message_id == message.message_id)) is not None:
            duplicates += 1
            continue
        result = create_request(db, ctx, client_id=client.id, body=message.body, subject=message.subject,
                                author=message.author, received_at=message.received_at, source="imap",
                                message_id=message.message_id)
        if result.fallback_reason:
            fallback = result.fallback_reason
        created += 1
    audit.record(db, org_id=ctx.org_id, action="promise.mail_synced", entity_type="organization",
                 entity_id=ctx.org_id, actor_type="user", actor_id=ctx.user_id,
                 details={"fetched": len(messages), "created": created, "duplicates": duplicates})
    return SyncOut(fetched=len(messages), created=created, duplicates=duplicates,
                   clients_created=clients_created, fallback_reason=fallback or None)
