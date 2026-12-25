"""ChangeRelay: a client's follow-up message becomes a preview, and a person applies or rejects it.

The preview says which promises and tasks would move, whether the person doing the work can make
the new date, and what stays. Nothing moves until someone with promises.manage applies it, and
then only the promises they left ticked. Everything else keeps its date.
"""
from dataclasses import dataclass
from datetime import date, datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.core.scoping import get_scoped_or_404, scoped_select
from app.db import utcnow
from app.deps import RequestContext
from app.modules.audit import service as audit
from app.modules.employees.models import Employee
from app.modules.plans.service import try_consume_ai
from app.modules.projects.service import end_of_day
from app.modules.promisedesk import change_reading, feasibility
from app.modules.promisedesk.change_reading import Change, Promise
from app.modules.promisedesk.models import ClientRequest, Commitment, PromiseChange
from app.modules.tasks.models import Task


class ChangeIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    body: str = Field(min_length=3, max_length=20000)


class ApplyItem(BaseModel):
    model_config = ConfigDict(extra="forbid")

    commitment_id: int
    new_date: date


class ApplyIn(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[ApplyItem] = Field(min_length=1, max_length=20)


class DateCheckOut(BaseModel):
    works: bool
    text: str


class ChangeItemOut(BaseModel):
    commitment_id: int
    title: str
    quote: Optional[str]  # None when a person picked the promise by hand
    old_date: date
    new_date: Optional[date]
    note: str
    works: Optional[bool]  # None: not checked, because there is no date yet
    check: str
    assignee: Optional[str]


class UnchangedOut(BaseModel):
    commitment_id: int
    title: str
    agreed_date: date
    finished: bool  # its work is already accepted, so it can't move


class ChangeOut(BaseModel):
    id: int
    request_id: int
    body: str
    status: str  # proposed | applied | rejected | replaced
    ai_model: Optional[str]
    fallback_reason: Optional[str]
    items: list[ChangeItemOut]
    unchanged: list[UnchangedOut]  # as they were when the preview was made
    created_at: datetime
    decided_at: Optional[datetime]


@dataclass
class _Agreed:
    commitment: Commitment
    task: Task | None

    @property
    def finished(self) -> bool:
        return self.task is not None and self.task.status == "done"


def _agreed(db: Session, ctx: RequestContext, request_id: int) -> list[_Agreed]:
    rows = db.execute(
        select(Commitment, Task).outerjoin(Task, (Task.id == Commitment.task_id) & (Task.org_id == Commitment.org_id))
        .where(Commitment.org_id == ctx.org_id, Commitment.request_id == request_id, Commitment.status == "confirmed")
        .order_by(Commitment.id)).all()
    return [_Agreed(c, t) for c, t in rows]


def _check(db: Session, ctx: RequestContext, item: _Agreed, day: date) -> DateCheckOut:
    """Can the new date be kept? The task's own hours aren't counted twice, and the person doing it is the one checked."""
    c, task = item.commitment, item.task
    today = utcnow().date()
    if day < today:
        return DateCheckOut(works=False, text="That date has passed.")
    assignee = task.assignee_id if task else None
    result = feasibility.check(db, ctx, c.needed_skills or [], c.estimated_hours, day, today=today,
                               reserved={assignee: -task.estimated_hours} if assignee else None, only_employee_id=assignee)
    return DateCheckOut(works=result.conflict_reason is None, text=result.conflict_reason or result.explanation)


def to_out(change: PromiseChange) -> ChangeOut:
    return ChangeOut(id=change.id, request_id=change.request_id, body=change.body, status=change.status,
                     ai_model=change.ai_model, fallback_reason=change.fallback_reason, items=change.items or [],
                     unchanged=change.unchanged or [], created_at=change.created_at, decided_at=change.decided_at)


def list_for(db: Session, org_id: int, request_id: int) -> list[ChangeOut]:
    rows = db.scalars(select(PromiseChange).where(
        PromiseChange.org_id == org_id, PromiseChange.request_id == request_id, PromiseChange.status != "replaced")
        .order_by(PromiseChange.id.desc()))
    return [to_out(c) for c in rows]


def check_date(db: Session, ctx: RequestContext, commitment_id: int, day: date | None) -> DateCheckOut:
    from app.modules.promisedesk.service import PromiseConflict

    c = get_scoped_or_404(db, Commitment, commitment_id, ctx)
    if c.status != "confirmed":
        raise PromiseConflict("Only an agreed promise can be checked for a new date.")
    task = db.scalar(scoped_select(Task, ctx).where(Task.id == c.task_id)) if c.task_id else None
    return _check(db, ctx, _Agreed(c, task), day or c.agreed_date)


def preview(db: Session, ctx: RequestContext, request_id: int, body: str) -> ChangeOut:
    """Read the client's message and store what would change. Moves nothing."""
    from app.modules.promisedesk import service

    request = get_scoped_or_404(db, ClientRequest, request_id, ctx)
    agreed = _agreed(db, ctx, request.id)
    movable = [a for a in agreed if not a.finished]
    if not movable:
        raise service.PromiseConflict(
            "All the work from this message is finished, so nothing can move." if agreed
            else "No date has been agreed yet. Confirm the promises first.")
    text, today = body.strip()[:20000], utcnow().date()
    promises = [Promise(a.commitment.id, a.commitment.title, a.commitment.source_phrase, a.commitment.agreed_date) for a in movable]

    # asked before anything is written: a slow model must not lock the database
    asked = service.ask_model(
        db, ctx, text, lambda sent: change_reading.request_for(sent, promises), change_reading.answer_schema(promises),
        lambda answer, sent: change_reading.check_answer(answer, text, promises, today, sent))
    found: list[Change] = asked.value if asked.model else change_reading.read_with_rules(text, promises, today)
    model, fallback = asked.model, asked.fallback
    allowance = try_consume_ai(db, ctx.org_id)
    if not allowance.allowed:
        model, fallback = None, allowance.message
        found = change_reading.read_with_rules(text, promises, today)

    by_id = {a.commitment.id: a for a in movable}
    names = {e.id: e.name for e in db.scalars(scoped_select(Employee, ctx))}
    items = []
    for change in sorted(found, key=lambda c: c.start):
        a = by_id[change.commitment_id]
        check = _check(db, ctx, a, change.new_date) if change.new_date else None
        items.append(ChangeItemOut(
            commitment_id=a.commitment.id, title=a.commitment.title, quote=change.quote, old_date=a.commitment.agreed_date,
            new_date=change.new_date, note=change.note, works=check.works if check else None,
            check=check.text if check else "The client gave no new day. Ask them, then fill it in.",
            assignee=names.get(a.task.assignee_id) if a.task else None))
    moving = {i.commitment_id for i in items}
    unchanged = [UnchangedOut(commitment_id=a.commitment.id, title=a.commitment.title, agreed_date=a.commitment.agreed_date,
                              finished=a.finished) for a in agreed if a.commitment.id not in moving]

    # one open preview per message: a new one replaces it
    db.execute(update(PromiseChange).where(PromiseChange.org_id == ctx.org_id, PromiseChange.request_id == request.id,
                                           PromiseChange.status == "proposed").values(status="replaced"))
    change = PromiseChange(org_id=ctx.org_id, request_id=request.id, body=text, status="proposed", ai_model=model,
                           fallback_reason=fallback or None, items=[i.model_dump(mode="json") for i in items],
                           unchanged=[u.model_dump(mode="json") for u in unchanged])
    db.add(change)
    db.flush()
    if asked.tried:
        service.log_model_run(db, ctx, "changerelay-read", asked, {"request_id": request.id, "characters": len(text)},
                              {"changes": len(items)})
    audit.record(db, org_id=ctx.org_id, action="promise.change_received", entity_type="promisedesk_request",
                 entity_id=request.id, actor_type="user", actor_id=ctx.user_id,
                 details={"change_id": change.id, "promises": len(items), "read_by": model or "built-in rules"})
    db.flush()
    return to_out(change)


def _close(db: Session, ctx: RequestContext, change: PromiseChange, status: str) -> None:
    """Decide a preview once; a double click gets a conflict."""
    from app.modules.promisedesk.service import PromiseConflict

    done = db.execute(update(PromiseChange).where(
        PromiseChange.id == change.id, PromiseChange.org_id == ctx.org_id, PromiseChange.status == "proposed")
        .values(status=status, decided_by_user_id=ctx.user_id, decided_at=utcnow()).execution_options(synchronize_session=False))
    db.refresh(change)
    if done.rowcount != 1:
        raise PromiseConflict(f"This change was already {change.status}. Reload to see it.")


def apply(db: Session, ctx: RequestContext, change_id: int, wanted: list[ApplyItem]) -> ChangeOut:
    """Move exactly the listed promises and their tasks, in one transaction. Nothing else changes."""
    from app.modules.promisedesk.service import PromiseConflict, PromiseInvalid

    change = get_scoped_or_404(db, PromiseChange, change_id, ctx)
    if len({w.commitment_id for w in wanted}) != len(wanted):
        raise PromiseInvalid("The same promise is listed twice. Nothing was saved.")
    _close(db, ctx, change, "applied")
    agreed = {a.commitment.id: a for a in _agreed(db, ctx, change.request_id)}
    seen = {i["commitment_id"]: i for i in change.items or []}
    dates_then = {**{u["commitment_id"]: u["agreed_date"] for u in change.unchanged or []},
                  **{i["commitment_id"]: i["old_date"] for i in change.items or []}}
    names = {e.id: e.name for e in db.scalars(scoped_select(Employee, ctx))}
    applied = []
    for w in wanted:
        a = agreed.get(w.commitment_id)
        if a is None:
            raise PromiseInvalid("One of these promises isn't an agreed promise of this message. Nothing was saved.")
        c, old = a.commitment, a.commitment.agreed_date
        if a.finished:
            raise PromiseConflict(f"{c.title} is already finished, so it can't move. Nothing was saved.")
        if dates_then.get(c.id) != str(old):
            raise PromiseConflict(f"The date of {c.title} changed after this preview was made. Preview the change again. Nothing was saved.")
        if w.new_date < utcnow().date():
            raise PromiseInvalid(f"The new date for {c.title} has passed. Nothing was saved.")
        if w.new_date == old:
            raise PromiseInvalid(f"{c.title} is already agreed for that day. Nothing was saved.")
        check = _check(db, ctx, a, w.new_date)
        c.agreed_date = w.new_date
        if a.task is not None:
            a.task.due_date = end_of_day(w.new_date)
        before = seen.get(c.id, {})
        applied.append(ChangeItemOut(
            commitment_id=c.id, title=c.title, quote=before.get("quote"), old_date=old, new_date=w.new_date,
            note=before.get("note", "") if before.get("new_date") == str(w.new_date) else "a person chose this day",
            works=check.works, check=check.text, assignee=names.get(a.task.assignee_id) if a.task else None))
        audit.record(db, org_id=ctx.org_id, action="promise.date_changed", entity_type="promisedesk_commitment",
                     entity_id=c.id, actor_type="user", actor_id=ctx.user_id,
                     details={"from": str(old), "to": str(w.new_date), "change_id": change.id, "task_id": c.task_id})
    moved = {i.commitment_id for i in applied}
    change.items = [i.model_dump(mode="json") for i in applied]
    change.unchanged = [UnchangedOut(commitment_id=a.commitment.id, title=a.commitment.title, agreed_date=a.commitment.agreed_date,
                                     finished=a.finished).model_dump(mode="json") for a in agreed.values() if a.commitment.id not in moved]
    db.flush()
    return to_out(change)


def reject(db: Session, ctx: RequestContext, change_id: int) -> ChangeOut:
    change = get_scoped_or_404(db, PromiseChange, change_id, ctx)
    _close(db, ctx, change, "rejected")
    audit.record(db, org_id=ctx.org_id, action="promise.change_rejected", entity_type="promisedesk_request",
                 entity_id=change.request_id, actor_type="user", actor_id=ctx.user_id, details={"change_id": change.id})
    db.flush()
    return to_out(change)
