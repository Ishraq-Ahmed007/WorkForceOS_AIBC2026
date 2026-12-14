"""The Executor: the only write path for an action card.

A person confirms the card first. The Executor then rechecks the card's
permission, expiry, claim lock and the *current* task state before calling the
same workflow code a human would use. Applying the same card twice is harmless.
"""
from dataclasses import dataclass
from datetime import timedelta

from sqlalchemy import update
from sqlalchemy.orm import Session

from app.core.scoping import get_scoped_or_404
from app.db import as_utc, utcnow
from app.deps import RequestContext
from app.modules.audit import service as audit
from app.modules.assistant import service
from app.modules.assistant.models import ActionCard
from app.modules.assistant.schemas import CARD_PAYLOADS, ApplyCardIn, ApplyCardOut
from app.modules.assistant.tools import executor_commit_tool
from app.modules.tasks import workflow
from app.modules.tasks.workflow import AssignBody

CLAIM_SECONDS = 300  # a stale lock is ignored after five minutes


@dataclass(frozen=True)
class ApplyResult:
    card_id: int
    status: str
    changed: bool
    message: str


def _mark_failed(db: Session, ctx: RequestContext, card: ActionCard, reason: str) -> None:
    card.status, card.failure_reason, card.locked_at = "failed", reason, None
    audit.record(db, org_id=ctx.org_id, action="card.failed", entity_type="action_card", entity_id=card.id,
                         actor_type="system", details={"kind": card.kind, "reason": reason})


def apply_card(db: Session, ctx: RequestContext, card_id: int) -> ApplyResult:
    """Apply a confirmed card once, or explain plainly why nothing was saved."""
    executor_commit_tool()  # fails loudly if another commit tool was added by mistake
    values = ApplyCardIn(card_id=card_id)
    card = get_scoped_or_404(db, ActionCard, values.card_id, ctx)  # other workspaces get 404

    if card.status == "applied":
        return ApplyResult(card.id, "applied", False, "This card was already applied once. Nothing else was saved.")

    service._require_card_permission(ctx, card)
    expires = as_utc(card.expires_at)
    if expires is not None and expires <= utcnow():
        card.status = "expired"
        audit.record(db, org_id=ctx.org_id, action="card.expired", entity_type="action_card", entity_id=card.id,
                             actor_type="system", details={"kind": card.kind})
        db.flush()
        raise service.CardConflict("This card expired. Nothing was saved; ask for a new card.")
    if card.status != "confirmed":
        raise service.CardConflict(f"This card is {card.status} now, so it can't be applied. Reload and check it.")

    locked = as_utc(card.locked_at)
    fresh_lock = locked is None or locked <= utcnow() - timedelta(seconds=CLAIM_SECONDS)
    if not fresh_lock:
        raise service.CardConflict("Someone is applying this card right now. Reload and try again in a moment.")
    claimed = db.execute(
        update(ActionCard).where(ActionCard.id == card.id, ActionCard.org_id == ctx.org_id,
                                         ActionCard.status == "confirmed", ActionCard.locked_at.is_(None))
        .values(locked_at=utcnow()).execution_options(synchronize_session=False))
    if claimed.rowcount != 1:
        raise service.CardConflict("This card was just applied or claimed. Reload and check its status.")

    try:
        payload = CARD_PAYLOADS[card.kind].model_validate(card.payload or {})
    except Exception as exc:
        reason = f"That {card.kind} card isn't valid any more: {exc}"
        _mark_failed(db, ctx, card, reason)
        db.flush()
        raise service.CardInvalid(reason) from exc

    try:
        if card.kind == "task.assign":
            workflow.assign_task(db, ctx, payload.task_id,
                                 AssignBody(employee_id=payload.employee_id, reason=payload.reason))
        else:
            raise service.CardInvalid(f"There is no executor for {card.kind!r} yet")
    except (workflow.WorkflowConflict, workflow.WorkflowForbidden, workflow.WorkflowInvalid,
            service.CardInvalid) as exc:
        reason = f"The card couldn't be applied: {exc} Nothing was saved."
        _mark_failed(db, ctx, card, reason)
        db.flush()
        raise service.CardConflict(reason) from exc
    except Exception as exc:
        reason = "The action could not be applied. Nothing was saved."
        _mark_failed(db, ctx, card, reason)
        db.flush()
        raise service.CardConflict(reason) from exc

    card.status, card.applied_at, card.applied_by_user_id = "applied", utcnow(), ctx.user_id
    card.locked_at, card.failure_reason = None, None
    audit.record(db, org_id=ctx.org_id, action="card.applied", entity_type="action_card", entity_id=card.id,
                         actor_type="user", actor_id=ctx.user_id,
                         details={"kind": card.kind, "summary": card.summary})
    db.flush()
    return ApplyResult(card.id, "applied", True, f"Applied once. {card.summary}")


def apply_card_output(result: ApplyResult) -> ApplyCardOut:
    return ApplyCardOut(card_id=result.card_id, status=result.status, changed=result.changed, message=result.message)
