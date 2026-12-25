"""PromiseDesk API. The workspace always comes from the login session."""
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core import permissions as P
from app.deps import RequestContext, get_db, require_permission
from app.modules.promisedesk import imap as imap_connector
from app.modules.promisedesk import service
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


@router.post("/imap/sync", response_model=SyncOut)
def sync(ctx: RequestContext = Depends(require_permission(P.CLIENTS_MANAGE)), db: Session = Depends(get_db)):
    """Read the configured inbox. No route here accepts credentials or a mailbox address."""
    return _write(db, lambda: service.sync_imap(db, ctx))
