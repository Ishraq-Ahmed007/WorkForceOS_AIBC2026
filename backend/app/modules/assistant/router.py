"""Agent core API: read the run log, decide on cards, and apply confirmed cards.

No route here lets a model choose a workspace or save a business change itself.
"""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core import permissions as P
from app.deps import RequestContext, get_current_context, get_db, require_permission
from app.modules.assistant import executor, service
from app.modules.assistant.schemas import ApplyCardOut, CardOut, RejectBody, RunOut

router = APIRouter(prefix="/api/agent", tags=["agent"])


def _decision(db: Session, action):
    """One card decision is one transaction; state failures are kept for the run log."""
    try:
        result = action()
        db.commit()
        return result
    except service.CardForbidden as exc:
        db.rollback()
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    except service.CardInvalid as exc:
        db.commit()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except service.CardConflict as exc:
        db.commit()
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except Exception:
        db.rollback()
        raise


@router.get("/cards", response_model=list[CardOut])
def cards(ctx: RequestContext = Depends(require_permission(P.AUDIT_VIEW)), db: Session = Depends(get_db)):
    """Cards proposed in the caller's workspace, newest first. Run-log data is manager-only."""
    return service.list_cards(db, ctx)


@router.get("/runs", response_model=list[RunOut])
def runs(ctx: RequestContext = Depends(require_permission(P.AUDIT_VIEW)), db: Session = Depends(get_db)):
    """Read-only run log: steps are recorded, capped at eight and redacted."""
    return service.list_runs(db, ctx)


@router.post("/cards/{card_id}/confirm", response_model=CardOut)
def confirm(card_id: int, ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    """A person with the card's permission says yes. Nothing changes yet."""
    return _decision(db, lambda: service.confirm_card(db, ctx, card_id))


@router.post("/cards/{card_id}/reject", response_model=CardOut)
def reject(card_id: int, body: RejectBody, ctx: RequestContext = Depends(get_current_context),
           db: Session = Depends(get_db)):
    """A person says no and records why."""
    return _decision(db, lambda: service.reject_card(db, ctx, card_id, body.reason))


@router.post("/cards/{card_id}/apply", response_model=ApplyCardOut)
def apply(card_id: int, ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    """The Executor applies a confirmed card once, after rechecking current state."""
    return _decision(db, lambda: executor.apply_card_output(executor.apply_card(db, ctx, card_id)))
