from datetime import date, datetime, time
from typing import Literal, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.core import permissions as P
from app.deps import RequestContext, get_db, require_permission
from app.modules.audit.service import AuditFilters, AuditPage, list_entries

router = APIRouter(prefix="/api/audit", tags=["audit"])


@router.get("", response_model=AuditPage)
def audit_log(
    area: Optional[Literal["projects", "tasks", "memory", "promises", "workspace", "agent", "system"]] = None,
    actor_type: Optional[Literal["user", "system"]] = None,
    project_id: Optional[int] = None,
    entity_type: Optional[Literal["project", "task", "memory", "organization", "member", "role", "invite",
                                   "agent_run", "action_card", "promisedesk_client", "promisedesk_request",
                                   "promisedesk_commitment"]] = None,
    entity_id: Optional[int] = None,
    created_from: Optional[date] = None,
    created_to: Optional[date] = None,
    q: Optional[str] = Query(default=None, max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    ctx: RequestContext = Depends(require_permission(P.AUDIT_VIEW)),  # entries can contain ratings and scores
    db: Session = Depends(get_db),
):
    """The workspace's audit trail, newest first. Read-only; entries are never edited or deleted."""
    filters = AuditFilters(
        area=area, actor_type=actor_type, project_id=project_id, entity_type=entity_type, entity_id=entity_id,
        created_from=datetime.combine(created_from, time.min) if created_from else None,
        created_to=datetime.combine(created_to, time.max) if created_to else None, q=q)
    return list_entries(db, ctx.org_id, filters, limit, offset)
