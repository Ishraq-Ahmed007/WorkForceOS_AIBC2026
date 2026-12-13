"""Request dependencies: DB session, the logged-in account, and the workspace context.

Authentication: a session token from the `axs_session` cookie (browsers) or an
`Authorization: Bearer <token>` header (API clients). Only a hash of the token
is stored. The workspace (organization) comes from the session's active
workspace and is checked against the account's memberships on every request;
the client never sends an organization id.
"""
from dataclasses import dataclass
from typing import Callable, Iterator, Optional

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import permissions as P
from app.db import SessionLocal
from app.modules.identity.models import Account, AuthSession
from app.modules.identity.service import find_session
from app.modules.orgs.models import User

SESSION_COOKIE = "axs_session"
NO_WORKSPACE = "No workspace selected. Choose or create a workspace first."


def get_db() -> Iterator[Session]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@dataclass(frozen=True)
class AuthInfo:
    session: AuthSession
    account: Account
    via_cookie: bool


def request_token(request: Request) -> tuple[Optional[str], bool]:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip(), False
    return request.cookies.get(SESSION_COOKIE), True


def get_auth(request: Request, db: Session = Depends(get_db)) -> AuthInfo:
    token, via_cookie = request_token(request)
    found = find_session(db, token or "")
    if found is None:
        raise HTTPException(status.HTTP_401_UNAUTHORIZED, "Please log in.")
    session, account = found
    return AuthInfo(session=session, account=account, via_cookie=via_cookie)


@dataclass(frozen=True)
class RequestContext:
    """Who is calling, in which workspace, with which permissions."""

    org_id: int
    user_id: int  # the membership (users.id)
    account_id: int
    employee_id: Optional[int]  # the member's work profile
    is_owner: bool
    permissions: frozenset[str]

    def can(self, permission: str) -> bool:
        return self.is_owner or permission in self.permissions


def member_permissions(db: Session, member: User) -> frozenset[str]:
    if member.is_owner:
        return P.ALL
    from app.modules.workspaces.models import MemberRole, Role

    perms: set[str] = set()
    for role_perms in db.scalars(select(Role.permissions).join(MemberRole, MemberRole.role_id == Role.id)
                                 .where(MemberRole.user_id == member.id, Role.org_id == member.org_id)):
        perms.update(role_perms or [])
    return frozenset(perms & P.ALL)


def context_for(db: Session, member: User) -> RequestContext:
    return RequestContext(org_id=member.org_id, user_id=member.id, account_id=member.account_id or 0,
                          employee_id=member.employee_id, is_owner=member.is_owner,
                          permissions=member_permissions(db, member))


def get_current_context(auth: AuthInfo = Depends(get_auth), db: Session = Depends(get_db)) -> RequestContext:
    org_id = auth.session.active_org_id
    if org_id is None:
        raise HTTPException(status.HTTP_403_FORBIDDEN, NO_WORKSPACE)
    member = db.scalar(select(User).where(User.org_id == org_id, User.account_id == auth.account.id,
                                          User.status == "active"))
    if member is None:  # removed from the workspace since the session chose it
        auth.session.active_org_id = None
        db.commit()
        raise HTTPException(status.HTTP_403_FORBIDDEN, NO_WORKSPACE)
    return context_for(db, member)


def require_permission(permission: str) -> Callable[..., RequestContext]:
    """Dependency: the caller must hold `permission` in the active workspace (owners hold all)."""
    if permission not in P.ALL:
        raise ValueError(f"unknown permission {permission!r}")

    def dependency(ctx: RequestContext = Depends(get_current_context)) -> RequestContext:
        if not ctx.can(permission):
            raise HTTPException(status.HTTP_403_FORBIDDEN,
                                f"You don't have permission for this ({P.CATALOG[permission].lower()}).")
        return ctx

    dependency.__name__ = f"require_{permission.replace('.', '_')}"
    return dependency
