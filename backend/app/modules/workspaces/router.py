"""Workspaces, members, roles and invite keys."""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import permissions as P
from app.deps import AuthInfo, RequestContext, get_auth, get_current_context, get_db, require_permission
from app.modules.employees.models import Employee
from app.modules.identity.models import Account
from app.modules.identity.router import SessionOut, session_out
from app.modules.identity.service import join_limiter
from app.modules.orgs.models import Department, Organization, User
from app.modules.workspaces import service
from app.modules.workspaces.models import Invite, MemberRole, Role

router = APIRouter(prefix="/api", tags=["workspaces"])


# ------------------------------------------------------------------ schemas
class CreateWorkspaceBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(max_length=100)
    title: Optional[str] = Field(default=None, max_length=100)  # the creator's position


class JoinBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(max_length=40)


class UpdateWorkspaceBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(max_length=100)


class RoleOut(BaseModel):
    id: int
    name: str
    color: str
    permissions: list[str]
    position: int
    is_default: bool
    member_count: int


class RoleBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(max_length=50)
    color: str = Field(default="#475569", max_length=7)
    permissions: list[str] = Field(default_factory=list, max_length=len(P.ALL))


class RoleUpdateBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: Optional[str] = Field(default=None, max_length=50)
    color: Optional[str] = Field(default=None, max_length=7)
    permissions: Optional[list[str]] = Field(default=None, max_length=len(P.ALL))


class MemberOut(BaseModel):
    id: int
    name: str
    email: Optional[str]  # only shown to people who manage members or invites
    title: Optional[str]
    department: Optional[str]
    employee_id: Optional[int]
    is_owner: bool
    status: str
    joined_at: datetime
    roles: list[RoleOut]


class MemberRolesBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    role_ids: list[int] = Field(max_length=50)


class InviteBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    note: str = Field(default="", max_length=120)
    role_ids: list[int] = Field(default_factory=list, max_length=50)
    employee_id: Optional[int] = None
    title: Optional[str] = Field(default=None, max_length=100)
    department_id: Optional[int] = None
    max_uses: int = Field(default=1, ge=1, le=100)
    expires_in_days: int = Field(default=7, ge=1, le=30)


class InviteOut(BaseModel):
    id: int
    hint: str
    note: str
    roles: list[str]
    employee_id: Optional[int]
    employee_name: Optional[str]
    title: Optional[str]
    department_id: Optional[int]
    max_uses: int
    uses: int
    expires_at: datetime
    created_at: datetime
    created_by: str
    state: str  # active | used | expired | revoked


class InviteCreated(InviteOut):
    code: str  # shown ONCE


class WorkspaceOut(BaseModel):
    id: int
    name: str
    slug: Optional[str]
    created_at: datetime
    owner_name: str
    member_count: int
    you: dict


class PermissionOut(BaseModel):
    name: str
    description: str


# ------------------------------------------------------------- workspaces
@router.post("/workspaces", response_model=SessionOut, status_code=201)
def create_workspace(body: CreateWorkspaceBody, auth: AuthInfo = Depends(get_auth), db: Session = Depends(get_db)):
    org, _ = service.create_workspace(db, auth.account, body.name, body.title)
    auth.session.active_org_id = org.id
    db.commit()
    return session_out(db, auth.account, org.id)


@router.post("/workspaces/{org_id}/switch", response_model=SessionOut)
def switch(org_id: int, auth: AuthInfo = Depends(get_auth), db: Session = Depends(get_db)):
    service.switch_workspace(db, auth.session, auth.account.id, org_id)
    db.commit()
    return session_out(db, auth.account, org_id)


@router.post("/workspaces/join", response_model=SessionOut)
def join(body: JoinBody, request: Request, auth: AuthInfo = Depends(get_auth), db: Session = Depends(get_db)):
    key = f"{request.client.host if request.client else '?'}|{auth.account.id}"
    if join_limiter.blocked(key):
        raise HTTPException(429, "Too many attempts with invalid keys. Wait 15 minutes and try again.")
    try:
        member = service.join_with_code(db, auth.account, body.code)
    except HTTPException as exc:
        db.rollback()
        if exc.status_code == 404:
            join_limiter.fail(key)
        raise
    auth.session.active_org_id = member.org_id
    db.commit()
    return session_out(db, auth.account, member.org_id)


@router.get("/workspace", response_model=WorkspaceOut)
def current_workspace(ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    org = db.get(Organization, ctx.org_id)
    owner = db.scalar(select(User).where(User.org_id == ctx.org_id, User.is_owner.is_(True)))
    from app.modules.plans.service import count_members

    return WorkspaceOut(id=org.id, name=org.name, slug=org.slug, created_at=org.created_at,
                        owner_name=owner.name if owner else "", member_count=count_members(db, ctx.org_id),
                        you={"member_id": ctx.user_id, "is_owner": ctx.is_owner,
                             "permissions": sorted(P.ALL if ctx.is_owner else ctx.permissions)})


@router.patch("/workspace", response_model=WorkspaceOut)
def update_workspace(body: UpdateWorkspaceBody, ctx: RequestContext = Depends(require_permission(P.WORKSPACE_MANAGE)),
                     db: Session = Depends(get_db)):
    name = body.name.strip()
    if not 2 <= len(name) <= 100:
        raise HTTPException(422, "Workspace names are 2 to 100 characters long.")
    org = db.get(Organization, ctx.org_id)
    if name != org.name:
        from app.modules.audit import service as audit

        audit.record(db, org_id=ctx.org_id, action="workspace.renamed", entity_type="organization",
                     entity_id=org.id, actor_type="user", actor_id=ctx.user_id,
                     details={"before": org.name, "after": name})
        org.name = name
    db.commit()
    return current_workspace(ctx, db)


@router.post("/workspace/leave", status_code=204)
def leave(ctx: RequestContext = Depends(get_current_context), auth: AuthInfo = Depends(get_auth),
          db: Session = Depends(get_db)):
    service.leave_workspace(db, ctx, auth.session)
    db.commit()


@router.get("/permissions", response_model=list[PermissionOut])
def permission_catalog(ctx: RequestContext = Depends(get_current_context)):
    return [PermissionOut(name=n, description=d) for n, d in P.CATALOG.items()]


# ------------------------------------------------------------------ roles
def _role_outs(db: Session, org_id: int) -> list[RoleOut]:
    counts: dict[int, int] = {}
    for (role_id,) in db.execute(select(MemberRole.role_id).join(User, User.id == MemberRole.user_id)
                                 .where(MemberRole.org_id == org_id, User.status == "active")):
        counts[role_id] = counts.get(role_id, 0) + 1
    return [RoleOut(id=r.id, name=r.name, color=r.color, permissions=sorted(r.permissions or []),
                    position=r.position, is_default=r.is_default, member_count=counts.get(r.id, 0))
            for r in service.roles_of(db, org_id)]


@router.get("/roles", response_model=list[RoleOut])
def list_roles(ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    return _role_outs(db, ctx.org_id)


@router.post("/roles", response_model=RoleOut, status_code=201)
def create_role(body: RoleBody, ctx: RequestContext = Depends(require_permission(P.ROLES_MANAGE)),
                db: Session = Depends(get_db)):
    role = service.create_role(db, ctx, body.name, body.color, body.permissions)
    db.commit()
    return next(r for r in _role_outs(db, ctx.org_id) if r.id == role.id)


@router.patch("/roles/{role_id}", response_model=RoleOut)
def update_role(role_id: int, body: RoleUpdateBody, ctx: RequestContext = Depends(require_permission(P.ROLES_MANAGE)),
                db: Session = Depends(get_db)):
    service.update_role(db, ctx, role_id, name=body.name, color=body.color, perms=body.permissions)
    db.commit()
    return next(r for r in _role_outs(db, ctx.org_id) if r.id == role_id)


@router.delete("/roles/{role_id}", status_code=204)
def delete_role(role_id: int, ctx: RequestContext = Depends(require_permission(P.ROLES_MANAGE)),
                db: Session = Depends(get_db)):
    service.delete_role(db, ctx, role_id)
    db.commit()


# ---------------------------------------------------------------- members
def _member_outs(db: Session, ctx: RequestContext, include_removed: bool = False) -> list[MemberOut]:
    show_email = ctx.can(P.MEMBERS_MANAGE) or ctx.can(P.MEMBERS_INVITE)
    roles = {r.id: r for r in _role_outs(db, ctx.org_id)}
    member_roles: dict[int, list[int]] = {}
    for user_id, role_id in db.execute(select(MemberRole.user_id, MemberRole.role_id)
                                       .where(MemberRole.org_id == ctx.org_id)):
        member_roles.setdefault(user_id, []).append(role_id)
    depts = {d.id: d.name for d in db.scalars(select(Department).where(Department.org_id == ctx.org_id))}
    q = (select(User, Employee, Account)
         .outerjoin(Employee, Employee.id == User.employee_id)
         .outerjoin(Account, Account.id == User.account_id)
         .where(User.org_id == ctx.org_id))
    if not include_removed:
        q = q.where(User.status == "active")
    out = []
    for user, emp, account in db.execute(q.order_by(User.is_owner.desc(), User.name)).tuples():
        out.append(MemberOut(
            id=user.id, name=user.name, email=account.email if (show_email and account) else None,
            title=emp.title if emp else None, department=depts.get(emp.department_id) if emp else None,
            employee_id=user.employee_id, is_owner=user.is_owner, status=user.status, joined_at=user.created_at,
            roles=sorted((roles[i] for i in member_roles.get(user.id, []) if i in roles), key=lambda r: r.position)))
    return out


@router.get("/members", response_model=list[MemberOut])
def list_members(include_removed: bool = False, ctx: RequestContext = Depends(get_current_context),
                 db: Session = Depends(get_db)):
    return _member_outs(db, ctx, include_removed=include_removed and ctx.can(P.MEMBERS_MANAGE))


@router.post("/members/{member_id}/roles", response_model=MemberOut)
def set_roles(member_id: int, body: MemberRolesBody,
              ctx: RequestContext = Depends(require_permission(P.MEMBERS_MANAGE)), db: Session = Depends(get_db)):
    service.set_member_roles(db, ctx, member_id, body.role_ids)
    db.commit()
    return next(m for m in _member_outs(db, ctx) if m.id == member_id)


@router.post("/members/{member_id}/remove", status_code=204)
def remove(member_id: int, ctx: RequestContext = Depends(require_permission(P.MEMBERS_MANAGE)),
           db: Session = Depends(get_db)):
    service.remove_member(db, ctx, member_id)
    db.commit()


# ---------------------------------------------------------------- invites
def _invite_out(db: Session, invite: Invite, roles: dict[int, str], names: dict[int, str]) -> InviteOut:
    emp_name = db.scalar(select(Employee.name).where(Employee.id == invite.employee_id)) if invite.employee_id else None
    return InviteOut(id=invite.id, hint=invite.code_hint, note=invite.note,
                     roles=[roles[i] for i in invite.role_ids or [] if i in roles],
                     employee_id=invite.employee_id, employee_name=emp_name, title=invite.title,
                     department_id=invite.department_id, max_uses=invite.max_uses, uses=invite.uses,
                     expires_at=invite.expires_at, created_at=invite.created_at,
                     created_by=names.get(invite.created_by_user_id, ""), state=service.invite_state(invite))


def _lookup(db: Session, org_id: int) -> tuple[dict[int, str], dict[int, str]]:
    roles = {r.id: r.name for r in service.roles_of(db, org_id)}
    names = dict(db.execute(select(User.id, User.name).where(User.org_id == org_id)).tuples().all())
    return roles, names


@router.get("/invites", response_model=list[InviteOut])
def list_invites(ctx: RequestContext = Depends(require_permission(P.MEMBERS_INVITE)), db: Session = Depends(get_db)):
    roles, names = _lookup(db, ctx.org_id)
    return [_invite_out(db, i, roles, names)
            for i in db.scalars(select(Invite).where(Invite.org_id == ctx.org_id).order_by(Invite.id.desc()))]


@router.post("/invites", response_model=InviteCreated, status_code=201)
def create_invite(body: InviteBody, ctx: RequestContext = Depends(require_permission(P.MEMBERS_INVITE)),
                  db: Session = Depends(get_db)):
    invite, code = service.create_invite(db, ctx, note=body.note, role_ids=body.role_ids,
                                         employee_id=body.employee_id, title=body.title,
                                         department_id=body.department_id, max_uses=body.max_uses,
                                         expires_in_days=body.expires_in_days)
    db.commit()
    roles, names = _lookup(db, ctx.org_id)
    return InviteCreated(**_invite_out(db, invite, roles, names).model_dump(), code=code)


@router.post("/invites/{invite_id}/revoke", response_model=InviteOut)
def revoke_invite(invite_id: int, ctx: RequestContext = Depends(require_permission(P.MEMBERS_INVITE)),
                  db: Session = Depends(get_db)):
    invite = service.revoke_invite(db, ctx, invite_id)
    db.commit()
    roles, names = _lookup(db, ctx.org_id)
    return _invite_out(db, invite, roles, names)
