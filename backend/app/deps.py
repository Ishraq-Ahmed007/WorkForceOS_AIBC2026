"""Request dependencies: DB session and the current (demo) user context.

DEMO SECURITY ONLY. The frontend sends `X-Demo-User: <demo_key>`. The
backend looks that user up and takes the organization from the database.
The client can never choose an org_id.
"""
from dataclasses import dataclass
from typing import Iterator, Optional

from fastapi import Depends, Header, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db import SessionLocal
from app.modules.orgs.models import User


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@dataclass(frozen=True)
class RequestContext:
    org_id: int
    user_id: int
    role: str
    employee_id: Optional[int]

    @property
    def is_manager(self) -> bool:
        return self.role == "manager"


def get_current_context(
    x_demo_user: Optional[str] = Header(default=None),
    db: Session = Depends(get_db),
) -> RequestContext:
    if not x_demo_user:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Missing X-Demo-User header")
    user = db.scalar(select(User).where(User.demo_key == x_demo_user))
    if user is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Unknown demo user")
    return RequestContext(org_id=user.org_id, user_id=user.id, role=user.role, employee_id=user.employee_id)


def require_manager(ctx: RequestContext = Depends(get_current_context)) -> RequestContext:
    if not ctx.is_manager:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Manager role required")
    return ctx
