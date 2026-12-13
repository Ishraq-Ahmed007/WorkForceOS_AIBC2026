from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.core import permissions as P
from app.deps import RequestContext, get_db, require_permission
from app.modules.approvals import service
from app.modules.approvals.service import ApprovalConflict, ApprovalInvalid, ApprovalNotFound, DecideBody

router = APIRouter(prefix="/api/approvals", tags=["approvals"])


class DecisionOut(BaseModel):
    id: int
    kind: str
    status: str
    note: str | None


@router.post("/{approval_id}/decide", response_model=DecisionOut)
def decide(
    approval_id: int,
    body: DecideBody,
    ctx: RequestContext = Depends(require_permission(P.PROJECTS_MANAGE)),
    db: Session = Depends(get_db),
):
    """Approve or reject an AI agent's request to use a sensitive tool."""
    try:
        request = service.decide_sensitive(db, ctx, approval_id, body)
        db.commit()
    except ApprovalNotFound as exc:
        db.rollback()
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except ApprovalConflict as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except ApprovalInvalid as exc:
        db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except Exception:
        db.rollback()
        raise
    return DecisionOut(id=request.id, kind=request.kind, status=request.status,
                       note=request.payload.get("outcome_note"))
