"""Action cards and the run log. This service only records proposals and decisions.

The workspace always comes from the request context; no tool argument, card
payload or model output can choose it. Business changes happen only in
executor.apply_card, never here.
"""
from datetime import timedelta
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core import permissions as P
from app.core.scoping import get_scoped_or_404, scoped_select
from app.db import as_utc, utcnow
from app.deps import RequestContext
from app.modules.audit import service as audit
from app.modules.assistant.models import ActionCard, AgentRun, AgentRunStep
from app.modules.assistant.schemas import (
    CARD_KINDS,
    CARD_PAYLOADS,
    CARD_PERMISSIONS,
    CardOut,
    RunOut,
    RunStepOut,
)
from app.modules.memory.redaction import redact
from app.modules.plans.service import try_consume_ai

MAX_TOOL_STEPS = 8
STEP_LIMIT_MESSAGE = (
    f"I stopped after {MAX_TOOL_STEPS} tool steps, the most one run may take. "
    "Nothing beyond those steps was proposed; ask again in smaller pieces."
)


class CardConflict(RuntimeError):
    """The card is not in a state that allows this action (409)."""


class CardForbidden(PermissionError):
    """The caller does not hold the permission this card needs (403)."""


class CardInvalid(ValueError):
    """The card's payload does not match its kind (422)."""


class StepLimitExceeded(RuntimeError):
    """The run used its eight tool steps."""


def redact_json(value: Any) -> Any:
    """Apply the lesson redactor to every string in tool inputs and outputs."""
    if isinstance(value, str):
        return redact(value)[0]
    if isinstance(value, dict):
        return {key: redact_json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [redact_json(item) for item in value]
    return value


def card_expiry() -> timedelta:
    return timedelta(hours=get_settings().card_expiry_hours)


def start_run(db: Session, ctx: RequestContext, trigger: str, playbook: str | None = None,
              model: str | None = None) -> AgentRun:
    """Open a run in the caller's workspace. Trigger choices are code, not model output."""
    if trigger not in ("chat", "screen", "worker", "mcp"):
        raise ValueError("Unknown trigger")
    run = AgentRun(org_id=ctx.org_id, trigger=trigger, playbook=playbook, status="running", model=model)
    db.add(run)
    db.flush()
    audit.record(db, org_id=ctx.org_id, action="agent.run_started", entity_type="agent_run", entity_id=run.id,
                 actor_type="user", actor_id=ctx.user_id,
                 details={"trigger": trigger, "playbook": playbook or "direct specialist"})
    return run


def record_step(db: Session, ctx: RequestContext, run: AgentRun, tool: str, kind: str,
                tool_input: dict, output: dict, duration_ms: int = 0) -> AgentRunStep:
    """Record one tool call. The ninth call is refused and ends the run."""
    if kind not in ("read", "compute", "propose"):
        raise ValueError("Only read, compute and propose tools may appear in a run log")
    if run.step_count >= MAX_TOOL_STEPS:
        run.status, run.finished_at = "limited", utcnow()
        run.fallback_reason = STEP_LIMIT_MESSAGE
        audit.record(db, org_id=ctx.org_id, action="agent.run_limited", entity_type="agent_run", entity_id=run.id,
                     actor_type="system", details={"steps": run.step_count})
        db.flush()
        raise StepLimitExceeded(STEP_LIMIT_MESSAGE)
    step = AgentRunStep(org_id=ctx.org_id, run_id=run.id, step_no=run.step_count + 1, tool=tool, kind=kind,
                        input=redact_json(tool_input), output=redact_json(output), duration_ms=duration_ms)
    db.add(step)
    run.step_count = step.step_no
    db.flush()
    return step


def finish_run(db: Session, ctx: RequestContext, run: AgentRun, card_ids: list[int],
               status: str = "completed", fallback_reason: str | None = None) -> AgentRun:
    run.status, run.finished_at, run.card_ids = status, utcnow(), card_ids
    if fallback_reason:
        run.fallback_reason = fallback_reason
    audit.record(db, org_id=ctx.org_id, action="agent.run_finished", entity_type="agent_run", entity_id=run.id,
                 actor_type="system", details={"status": status, "cards": card_ids})
    db.flush()
    return run


def propose_card(db: Session, ctx: RequestContext, *, run_id: int, kind: str, payload: dict,
                 summary: str, citations: list[str], proposed_by: str, idempotency_key: str,
                 expires_at: Any = None, ai_call: bool = True) -> ActionCard:
    """Store one validated proposal. An existing idempotency key returns its card unchanged."""
    if kind not in CARD_KINDS:
        raise CardInvalid(f"Unknown action card kind {kind!r}")
    try:
        data = CARD_PAYLOADS[kind].model_validate(payload)
    except Exception as exc:
        raise CardInvalid(f"That {kind} proposal isn't valid: {exc}") from exc
    run = get_scoped_or_404(db, AgentRun, run_id, ctx)  # a run from another workspace looks like 404
    existing = db.scalar(scoped_select(ActionCard, ctx).where(ActionCard.idempotency_key == idempotency_key))
    if existing is not None:
        return existing

    fallback = ""
    if ai_call:
        allowance = try_consume_ai(db, ctx.org_id)
        if not allowance.allowed:
            fallback = allowance.message
            run.fallback_reason = (f"{run.fallback_reason or ''} {fallback}").strip()

    card = ActionCard(
        org_id=ctx.org_id, run_id=run.id, kind=kind, payload=redact_json(data.model_dump(mode="json")),
        summary=redact(summary.strip())[0], citations=redact_json(list(citations)), status="proposed",
        proposed_by=proposed_by,
        requires_permission=CARD_PERMISSIONS[kind], idempotency_key=idempotency_key,
        expires_at=expires_at or utcnow() + card_expiry(),
        used_rules_fallback=bool(fallback), fallback_reason=fallback or None,
    )
    db.add(card)
    db.flush()
    run.card_ids = list(run.card_ids or []) + [card.id]
    audit.record(db, org_id=ctx.org_id, action="card.proposed", entity_type="action_card", entity_id=card.id,
                 actor_type="system", details={"kind": kind, "summary": card.summary, "run_id": run.id})
    return card


def _load_card(db: Session, ctx: RequestContext, card_id: int) -> ActionCard:
    return get_scoped_or_404(db, ActionCard, card_id, ctx)


def _check_expiry(db: Session, ctx: RequestContext, card: ActionCard) -> None:
    expires = as_utc(card.expires_at)
    if expires is None or expires > utcnow():
        return
    card.status = "expired"
    audit.record(db, org_id=ctx.org_id, action="card.expired", entity_type="action_card", entity_id=card.id,
                 actor_type="system", details={"kind": card.kind})
    db.flush()
    raise CardConflict("This card expired before anyone confirmed it. Nothing was saved; ask for a new one.")


def list_cards(db: Session, ctx: RequestContext) -> list[CardOut]:
    cards = db.scalars(scoped_select(ActionCard, ctx).order_by(ActionCard.id.desc()).limit(200)).all()
    return [_card_out(c) for c in cards]


def _card_out(card: ActionCard) -> CardOut:
    return CardOut(
        id=card.id, kind=card.kind, payload=card.payload or {}, summary=card.summary,
        citations=card.citations or [], status=card.status, proposed_by=card.proposed_by, run_id=card.run_id,
        requires_permission=card.requires_permission, created_at=card.created_at, expires_at=card.expires_at,
        confirmed_by_user_id=card.confirmed_by_user_id, confirmed_at=card.confirmed_at,
        applied_by_user_id=card.applied_by_user_id, applied_at=card.applied_at,
        failure_reason=card.failure_reason, rejected_reason=card.rejected_reason,
        used_rules_fallback=card.used_rules_fallback, fallback_reason=card.fallback_reason,
    )


def _require_card_permission(ctx: RequestContext, card: ActionCard) -> None:
    if not ctx.can(card.requires_permission):
        raise CardForbidden("You don't have permission to decide on this card "
                            f"({P.CATALOG.get(card.requires_permission, card.requires_permission).lower()}).")


def confirm_card(db: Session, ctx: RequestContext, card_id: int) -> CardOut:
    card = _load_card(db, ctx, card_id)
    _require_card_permission(ctx, card)
    _check_expiry(db, ctx, card)
    claimed = db.execute(update(ActionCard).where(ActionCard.id == card.id, ActionCard.org_id == ctx.org_id,
                                                  ActionCard.status == "proposed")
                         .values(confirmed_by_user_id=ctx.user_id, confirmed_at=utcnow())
                         .execution_options(synchronize_session=False))
    if claimed.rowcount != 1:
        raise CardConflict("This card was already decided or applied. Reload and check its status.")
    card.status = "confirmed"
    audit.record(db, org_id=ctx.org_id, action="card.confirmed", entity_type="action_card", entity_id=card.id,
                 actor_type="user", actor_id=ctx.user_id, details={"kind": card.kind, "summary": card.summary})
    db.flush()
    db.refresh(card)
    return _card_out(card)


def reject_card(db: Session, ctx: RequestContext, card_id: int, reason: str) -> CardOut:
    card = _load_card(db, ctx, card_id)
    _require_card_permission(ctx, card)
    if card.status in ("applied", "rejected", "expired", "failed"):
        raise CardConflict(f"This card is already {card.status}; it can't be rejected now.")
    card.status, card.rejected_reason = "rejected", reason.strip()
    audit.record(db, org_id=ctx.org_id, action="card.rejected", entity_type="action_card", entity_id=card.id,
                 actor_type="user", actor_id=ctx.user_id, details={"kind": card.kind, "reason": card.rejected_reason})
    db.flush()
    return _card_out(card)


def run_out(db: Session, run: AgentRun) -> RunOut:
    steps = db.scalars(select(AgentRunStep).where(AgentRunStep.run_id == run.id,
                                                 AgentRunStep.org_id == run.org_id)
                       .order_by(AgentRunStep.step_no)).all()
    return RunOut(
        id=run.id, trigger=run.trigger, playbook=run.playbook, status=run.status, model=run.model,
        fallback_reason=run.fallback_reason, step_count=run.step_count, card_ids=run.card_ids or [],
        created_at=run.created_at, finished_at=run.finished_at,
        steps=[RunStepOut(id=s.id, step_no=s.step_no, tool=s.tool, kind=s.kind, input=s.input or {},
                          output=s.output or {}, duration_ms=s.duration_ms, created_at=s.created_at) for s in steps],
    )


def list_runs(db: Session, ctx: RequestContext) -> list[RunOut]:
    runs = db.scalars(scoped_select(AgentRun, ctx).order_by(AgentRun.id.desc()).limit(200)).all()
    return [run_out(db, run) for run in runs]


def public_error(exc: Exception) -> str:
    """Plain English for an unexpected failure, without internals."""
    return str(exc) or "The action could not be applied."
