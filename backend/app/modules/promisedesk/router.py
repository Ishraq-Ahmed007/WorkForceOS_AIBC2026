"""PromiseDesk and ChangeRelay API. The workspace always comes from the login session."""
from datetime import date
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core import permissions as P
from app.deps import RequestContext, get_db, require_permission
from app.modules.promisedesk import imap as imap_connector
from app.modules.promisedesk import changes, service
from app.modules.promisedesk.schemas import (
    ClientIn,
    ClientOut,
    CommitmentOut,
    ConfirmIn,
    DeclineIn,
    RequestIn,
    RequestOut,
    SyncOut,
)

router = APIRouter(prefix="/api/promisedesk", tags=["promisedesk"])


def _write(db: Session, action):
    try:
        result = action()
        db.commit()
        return result
    except service.PromiseConflict as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except service.PromiseInvalid as exc:
        db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except imap_connector.ConnectorDisabled as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except Exception:
        db.rollback()
        raise


@router.get("/clients", response_model=list[ClientOut])
def clients(ctx: RequestContext = Depends(require_permission(P.CLIENTS_MANAGE)), db: Session = Depends(get_db)):
    return service.list_clients(db, ctx)


@router.post("/clients", response_model=ClientOut, status_code=status.HTTP_201_CREATED)
def create_client(body: ClientIn, ctx: RequestContext = Depends(require_permission(P.CLIENTS_MANAGE)),
                  db: Session = Depends(get_db)):
    return _write(db, lambda: service.create_client(db, ctx, name=body.name,
                                                    contact_email=body.contact_email, notes=body.notes))


@router.get("/requests", response_model=list[RequestOut])
def requests(ctx: RequestContext = Depends(require_permission(P.PROMISES_MANAGE)), db: Session = Depends(get_db)):
    return service.list_requests(db, ctx)


@router.post("/requests", response_model=RequestOut, status_code=status.HTTP_201_CREATED)
def create_request(body: RequestIn, ctx: RequestContext = Depends(require_permission(P.PROMISES_MANAGE)),
                   db: Session = Depends(get_db)):
    return _write(db, lambda: service.create_request(db, ctx, client_id=body.client_id, body=body.body,
                                                     subject=body.subject, author=body.author,
                                                     received_at=body.received_at, source=body.source))


@router.get("/commitments", response_model=list[CommitmentOut])
def commitments(ctx: RequestContext = Depends(require_permission(P.PROMISES_MANAGE)), db: Session = Depends(get_db)):
    return service.list_commitments(db, ctx)


@router.post("/commitments/{commitment_id}/confirm", response_model=CommitmentOut)
def confirm(commitment_id: int, body: ConfirmIn,
            ctx: RequestContext = Depends(require_permission(P.PROMISES_MANAGE)), db: Session = Depends(get_db)):
    return _write(db, lambda: service.confirm_commitment(db, ctx, commitment_id, body.agreed_date))


@router.post("/commitments/{commitment_id}/decline", response_model=CommitmentOut)
def decline(commitment_id: int, body: DeclineIn,
            ctx: RequestContext = Depends(require_permission(P.PROMISES_MANAGE)), db: Session = Depends(get_db)):
    return _write(db, lambda: service.decline_commitment(db, ctx, commitment_id, body.reason))


@router.get("/commitments/{commitment_id}/check", response_model=changes.DateCheckOut)
def check_date(commitment_id: int, day: Optional[date] = None,
               ctx: RequestContext = Depends(require_permission(P.PROMISES_MANAGE)), db: Session = Depends(get_db)):
    """Could an agreed promise be kept on another day? Reads only."""
    return _write(db, lambda: changes.check_date(db, ctx, commitment_id, day))


@router.post("/requests/{request_id}/changes", response_model=changes.ChangeOut, status_code=status.HTTP_201_CREATED)
def preview_change(request_id: int, body: changes.ChangeIn,
                   ctx: RequestContext = Depends(require_permission(P.PROMISES_MANAGE)), db: Session = Depends(get_db)):
    """Read a client's follow-up message and show what would move. Moves nothing."""
    return _write(db, lambda: changes.preview(db, ctx, request_id, body.body))


@router.post("/changes/{change_id}/apply", response_model=changes.ChangeOut)
def apply_change(change_id: int, body: changes.ApplyIn,
                 ctx: RequestContext = Depends(require_permission(P.PROMISES_MANAGE)), db: Session = Depends(get_db)):
    """Move the listed promises and their tasks. Everything else keeps its date."""
    return _write(db, lambda: changes.apply(db, ctx, change_id, body.items))


@router.post("/changes/{change_id}/reject", response_model=changes.ChangeOut)
def reject_change(change_id: int, ctx: RequestContext = Depends(require_permission(P.PROMISES_MANAGE)),
                  db: Session = Depends(get_db)):
    return _write(db, lambda: changes.reject(db, ctx, change_id))


@router.post("/imap/sync", response_model=SyncOut)
def sync(ctx: RequestContext = Depends(require_permission(P.CLIENTS_MANAGE)), db: Session = Depends(get_db)):
    """Read the configured inbox. No route here accepts credentials or a mailbox address."""
    return _write(db, lambda: service.sync_imap(db, ctx))
