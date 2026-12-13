"""Workspaces: create, switch, invite keys, joining, members and roles.

Rules that protect a workspace:
  * The owner has every permission, can't be removed and can't leave
    (ownership transfer comes later).
  * Nobody can give out a permission they don't hold (owners excepted):
    not through a role's permissions, a role assignment or an invite key.
  * A non-owner can't change or remove a member who holds permissions they
    don't hold themselves (a Manager can't remove an Admin).
  * Every change is written to the audit log in the same transaction.
"""
import re
import secrets
from datetime import timedelta
from typing import Optional

from fastapi import HTTPException, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core import permissions as P
from app.db import as_utc, utcnow
from app.deps import RequestContext, member_permissions
from app.industry.loader import load_industry_package
from app.modules.agents.models import AIAgent
from app.modules.audit import service as audit
from app.modules.employees.models import Employee, Skill
from app.modules.identity.models import Account, AuthSession
from app.modules.identity.service import hash_token
from app.modules.orgs.models import Department, Organization, User
from app.modules.workspaces.models import Invite, MemberRole, Role

CODE_ALPHABET = "23456789ABCDEFGHJKMNPQRSTVWXYZ"  # no 0/O, 1/I/L, U: easy to read aloud
CODE_GROUPS, CODE_GROUP_LEN = 4, 4  # 16 characters ~ 78 bits


def _err(code: int, message: str) -> HTTPException:
    return HTTPException(code, message)


# ------------------------------------------------------------------ helpers
def slugify(name: str) -> str:
    base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:40] or "workspace"
    return f"{base}-{''.join(secrets.choice('abcdefghjkmnpqrstuvwxyz23456789') for _ in range(5))}"


def generate_code() -> str:
    groups = ["".join(secrets.choice(CODE_ALPHABET) for _ in range(CODE_GROUP_LEN)) for _ in range(CODE_GROUPS)]
    return "AXS-" + "-".join(groups)


def normalize_code(code: str) -> str:
    """Accept keys typed in lowercase, with spaces or without dashes."""
    raw = re.sub(r"[^A-Za-z0-9]", "", code).upper()
    if raw.startswith("AXS"):
        raw = raw[3:]
    if len(raw) != CODE_GROUPS * CODE_GROUP_LEN:
        return ""
    return "AXS-" + "-".join(raw[i:i + CODE_GROUP_LEN] for i in range(0, len(raw), CODE_GROUP_LEN))


def roles_of(db: Session, org_id: int) -> list[Role]:
    return list(db.scalars(select(Role).where(Role.org_id == org_id).order_by(Role.position, Role.id)))


def default_role(db: Session, org_id: int) -> Role:
    role = db.scalar(select(Role).where(Role.org_id == org_id, Role.is_default.is_(True)))
    if role is None:  # pragma: no cover - every workspace is created with one
        raise _err(500, "This workspace has no default role.")
    return role


def _roles_by_ids(db: Session, org_id: int, role_ids: list[int]) -> list[Role]:
    ids = sorted(set(role_ids))
    roles = list(db.scalars(select(Role).where(Role.org_id == org_id, Role.id.in_(ids)))) if ids else []
    if len(roles) != len(ids):
        raise _err(422, "One or more roles don't exist in this workspace.")
    return roles


def _check_can_grant(ctx: RequestContext, perms: set[str]) -> None:
    if ctx.is_owner:
        return
    missing = sorted(perms - set(ctx.permissions))
    if missing:
        raise _err(403, "You can't give out permissions you don't have yourself: " + ", ".join(missing))


def _member_or_404(db: Session, ctx: RequestContext, member_id: int) -> User:
    member = db.scalar(select(User).where(User.org_id == ctx.org_id, User.id == member_id))
    if member is None:
        raise _err(404, "Member not found")
    return member


def _check_can_manage(db: Session, ctx: RequestContext, member: User) -> None:
    if member.is_owner:
        raise _err(403, "The workspace owner can't be changed or removed.")
    if not ctx.is_owner and not member_permissions(db, member) <= ctx.permissions:
        raise _err(403, "This member has permissions you don't have, so you can't change them.")


# ----------------------------------------------------------------- creation
def create_default_roles(db: Session, org_id: int) -> dict[str, Role]:
    roles = {}
    for position, spec in enumerate(P.DEFAULT_ROLES):
        role = Role(org_id=org_id, name=spec["name"], color=spec["color"], permissions=list(spec["permissions"]),
                    position=position, is_default=spec["is_default"])
        db.add(role)
        roles[spec["name"]] = role
    db.flush()
    return roles


def add_starter_content(db: Session, org_id: int, package_name: str) -> None:
    """Skills, departments and AI agents from the industry package (no people, no projects)."""
    pkg = load_industry_package(package_name)
    db.add_all([Skill(org_id=org_id, name=s.name, category=s.category) for s in pkg.skills])
    db.add_all([Department(org_id=org_id, name=d) for d in pkg.departments])
    for a in pkg.demo_organization.agents:
        db.add(AIAgent(org_id=org_id, name=a.name, description=a.description,
                       capabilities=a.capabilities, allowed_tools=a.allowed_tools))
    db.flush()


def create_workspace(db: Session, account: Account, name: str, title: Optional[str] = None,
                     package: str = "software_company") -> tuple[Organization, User]:
    name = name.strip()
    if not 2 <= len(name) <= 100:
        raise _err(422, "Workspace names are 2 to 100 characters long.")
    org = Organization(slug=slugify(name), name=name, industry_package=package)
    db.add(org)
    db.flush()
    create_default_roles(db, org.id)
    add_starter_content(db, org.id, package)
    employee = Employee(org_id=org.id, name=account.display_name, title=(title or "Owner").strip()[:100] or "Owner")
    db.add(employee)
    db.flush()
    owner = User(org_id=org.id, account_id=account.id, name=account.display_name, is_owner=True,
                 status="active", employee_id=employee.id)
    db.add(owner)
    db.flush()
    from app.modules.plans import service as plans  # avoid an import cycle at module load

    plans.start_free_plan(db, org.id)
    audit.record(db, org_id=org.id, action="workspace.created", entity_type="organization", entity_id=org.id,
                 actor_type="user", actor_id=owner.id, details={"name": name, "package": package})
    return org, owner


# ------------------------------------------------------------ memberships
def memberships(db: Session, account_id: int) -> list[tuple[User, Organization]]:
    return list(db.execute(
        select(User, Organization).join(Organization, Organization.id == User.org_id)
        .where(User.account_id == account_id, User.status == "active").order_by(Organization.name)
    ).tuples())


def switch_workspace(db: Session, session: AuthSession, account_id: int, org_id: int) -> User:
    member = db.scalar(select(User).where(User.org_id == org_id, User.account_id == account_id,
                                          User.status == "active"))
    if member is None:
        raise _err(404, "Workspace not found")
    session.active_org_id = org_id
    return member


# ---------------------------------------------------------------- invites
def create_invite(db: Session, ctx: RequestContext, *, note: str = "", role_ids: Optional[list[int]] = None,
                  employee_id: Optional[int] = None, title: Optional[str] = None,
                  department_id: Optional[int] = None, max_uses: int = 1, expires_in_days: int = 7
                  ) -> tuple[Invite, str]:
    roles = _roles_by_ids(db, ctx.org_id, role_ids or [])
    _check_can_grant(ctx, {p for r in roles for p in r.permissions})
    if employee_id is not None:
        emp = db.scalar(select(Employee).where(Employee.org_id == ctx.org_id, Employee.id == employee_id))
        if emp is None:
            raise _err(422, "That work profile doesn't exist in this workspace.")
        if db.scalar(select(User.id).where(User.org_id == ctx.org_id, User.employee_id == employee_id,
                                           User.status == "active")) is not None:
            raise _err(409, "That work profile already belongs to a member.")
        if max_uses != 1:
            raise _err(422, "A key for one person's profile can only be used once.")
    if department_id is not None and db.scalar(select(Department.id).where(
            Department.org_id == ctx.org_id, Department.id == department_id)) is None:
        raise _err(422, "That department doesn't exist in this workspace.")
    from app.modules.plans import service as plans

    plans.check_can_add_members(db, ctx.org_id, adding=1)  # refuse new keys while the plan is full
    code = generate_code()
    invite = Invite(org_id=ctx.org_id, code_hash=hash_token(code), code_hint=code[-4:],
                    created_by_user_id=ctx.user_id, note=note.strip()[:120], role_ids=[r.id for r in roles],
                    employee_id=employee_id, title=(title or None) and title.strip()[:100],
                    department_id=department_id, max_uses=max_uses,
                    expires_at=utcnow() + timedelta(days=expires_in_days))
    db.add(invite)
    db.flush()
    audit.record(db, org_id=ctx.org_id, action="invite.created", entity_type="invite", entity_id=invite.id,
                 actor_type="user", actor_id=ctx.user_id,
                 details={"note": invite.note, "max_uses": max_uses, "roles": [r.name for r in roles],
                          "hint": invite.code_hint})
    return invite, code


def invite_state(invite: Invite) -> str:
    if invite.revoked_at is not None:
        return "revoked"
    if invite.uses >= invite.max_uses:
        return "used"
    if as_utc(invite.expires_at) <= utcnow():
        return "expired"
    return "active"


def revoke_invite(db: Session, ctx: RequestContext, invite_id: int) -> Invite:
    invite = db.scalar(select(Invite).where(Invite.org_id == ctx.org_id, Invite.id == invite_id))
    if invite is None:
        raise _err(404, "Invite not found")
    if invite.revoked_at is None:
        invite.revoked_at = utcnow()
        audit.record(db, org_id=ctx.org_id, action="invite.revoked", entity_type="invite", entity_id=invite.id,
                     actor_type="user", actor_id=ctx.user_id, details={"hint": invite.code_hint})
    return invite


def join_with_code(db: Session, account: Account, code: str) -> User:
    normalized = normalize_code(code)
    invite = db.scalar(select(Invite).where(Invite.code_hash == hash_token(normalized))) if normalized else None
    if invite is None or invite_state(invite) != "active":
        raise _err(404, "This key isn't valid. It may be mistyped, used up, expired or revoked. "
                        "Ask your manager for a new one.")
    org_id = invite.org_id
    existing = db.scalar(select(User).where(User.org_id == org_id, User.account_id == account.id))
    if existing is not None and existing.status == "active":
        raise _err(409, "You're already a member of this workspace.")
    from app.modules.plans import service as plans

    plans.check_can_add_members(db, org_id, adding=1)

    # claim one use atomically: two people can't both use a single-use key
    claimed = db.execute(update(Invite).where(Invite.id == invite.id, Invite.uses < Invite.max_uses,
                                              Invite.revoked_at.is_(None))
                         .values(uses=Invite.uses + 1)).rowcount
    if claimed != 1:
        raise _err(409, "This key was just used up. Ask your manager for a new one.")

    employee_id = invite.employee_id
    if employee_id is not None and db.scalar(select(User.id).where(
            User.org_id == org_id, User.employee_id == employee_id, User.status == "active")) is not None:
        employee_id = None  # profile was claimed meanwhile: make a fresh one instead
    if employee_id is None and existing is not None and existing.employee_id is not None:
        employee_id = existing.employee_id  # rejoining: keep the old work profile and its history
    if employee_id is None:
        emp = Employee(org_id=org_id, name=account.display_name, title=invite.title or "Team member",
                       department_id=invite.department_id)
        db.add(emp)
        db.flush()
        employee_id = emp.id

    if existing is not None:  # a removed member coming back
        member = existing
        member.status, member.employee_id, member.name = "active", employee_id, account.display_name
        db.execute(delete(MemberRole).where(MemberRole.user_id == member.id))
    else:
        member = User(org_id=org_id, account_id=account.id, name=account.display_name, is_owner=False,
                      status="active", employee_id=employee_id)
        db.add(member)
        db.flush()

    roles = list(db.scalars(select(Role).where(Role.org_id == org_id, Role.id.in_(invite.role_ids or [])))) \
        or [default_role(db, org_id)]
    db.add_all([MemberRole(org_id=org_id, user_id=member.id, role_id=r.id) for r in roles])
    audit.record(db, org_id=org_id, action="member.joined", entity_type="member", entity_id=member.id,
                 actor_type="user", actor_id=member.id,
                 details={"invite_id": invite.id, "hint": invite.code_hint, "roles": [r.name for r in roles]})
    return member


# ---------------------------------------------------------------- members
def set_member_roles(db: Session, ctx: RequestContext, member_id: int, role_ids: list[int]) -> User:
    member = _member_or_404(db, ctx, member_id)
    if member.status != "active":
        raise _err(409, "This person is no longer a member.")
    _check_can_manage(db, ctx, member)
    roles = _roles_by_ids(db, ctx.org_id, role_ids)
    before = {r.name for r in db.scalars(select(Role).join(MemberRole, MemberRole.role_id == Role.id)
                                         .where(MemberRole.user_id == member.id))}
    _check_can_grant(ctx, {p for r in roles for p in r.permissions})
    db.execute(delete(MemberRole).where(MemberRole.user_id == member.id))
    db.add_all([MemberRole(org_id=ctx.org_id, user_id=member.id, role_id=r.id) for r in roles])
    audit.record(db, org_id=ctx.org_id, action="member.roles_changed", entity_type="member", entity_id=member.id,
                 actor_type="user", actor_id=ctx.user_id,
                 details={"before": sorted(before), "after": sorted(r.name for r in roles)})
    return member


def remove_member(db: Session, ctx: RequestContext, member_id: int) -> User:
    member = _member_or_404(db, ctx, member_id)
    if member.id == ctx.user_id:
        raise _err(409, "To leave the workspace yourself, use “Leave workspace”.")
    _check_can_manage(db, ctx, member)
    if member.status != "active":
        return member
    member.status = "removed"
    db.execute(delete(MemberRole).where(MemberRole.user_id == member.id))
    audit.record(db, org_id=ctx.org_id, action="member.removed", entity_type="member", entity_id=member.id,
                 actor_type="user", actor_id=ctx.user_id, details={"name": member.name})
    return member


def leave_workspace(db: Session, ctx: RequestContext, session: AuthSession) -> None:
    member = _member_or_404(db, ctx, ctx.user_id)
    if member.is_owner:
        raise _err(409, "The owner can't leave the workspace.")
    member.status = "removed"
    db.execute(delete(MemberRole).where(MemberRole.user_id == member.id))
    session.active_org_id = None
    audit.record(db, org_id=ctx.org_id, action="member.left", entity_type="member", entity_id=member.id,
                 actor_type="user", actor_id=member.id, details={"name": member.name})


# ------------------------------------------------------------------ roles
def _clean_role_fields(name: str, color: str) -> tuple[str, str]:
    name = name.strip()
    if not 1 <= len(name) <= 50:
        raise _err(422, "Role names are 1 to 50 characters long.")
    if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
        raise _err(422, "Colours look like #1d4ed8.")
    return name, color.lower()


def _name_taken(db: Session, org_id: int, name: str, except_id: Optional[int] = None) -> bool:
    q = select(Role.id).where(Role.org_id == org_id, func.lower(Role.name) == name.lower())
    if except_id is not None:
        q = q.where(Role.id != except_id)
    return db.scalar(q) is not None


def create_role(db: Session, ctx: RequestContext, name: str, color: str, perms: list[str]) -> Role:
    from app.modules.plans import service as plans

    plans.require_feature(db, ctx.org_id, "custom_roles")
    name, color = _clean_role_fields(name, color)
    try:
        perms = P.validate(perms)
    except ValueError as exc:
        raise _err(422, str(exc)) from exc
    _check_can_grant(ctx, set(perms))
    if _name_taken(db, ctx.org_id, name):
        raise _err(409, "A role with this name already exists.")
    position = (db.scalar(select(func.max(Role.position)).where(Role.org_id == ctx.org_id)) or 0) + 1
    role = Role(org_id=ctx.org_id, name=name, color=color, permissions=perms, position=position, is_default=False)
    db.add(role)
    db.flush()
    audit.record(db, org_id=ctx.org_id, action="role.created", entity_type="role", entity_id=role.id,
                 actor_type="user", actor_id=ctx.user_id, details={"name": name, "permissions": perms})
    return role


def update_role(db: Session, ctx: RequestContext, role_id: int, *, name: Optional[str] = None,
                color: Optional[str] = None, perms: Optional[list[str]] = None) -> Role:
    role = db.scalar(select(Role).where(Role.org_id == ctx.org_id, Role.id == role_id))
    if role is None:
        raise _err(404, "Role not found")
    new_name, new_color = _clean_role_fields(name if name is not None else role.name,
                                             color if color is not None else role.color)
    changes: dict = {}
    if perms is not None:
        try:
            perms = P.validate(perms)
        except ValueError as exc:
            raise _err(422, str(exc)) from exc
        # adding OR removing a permission both need the editor to hold it
        _check_can_grant(ctx, set(perms) ^ set(role.permissions))
        if set(perms) != set(role.permissions):
            from app.modules.plans import service as plans

            plans.require_feature(db, ctx.org_id, "custom_roles")
            changes["permissions"] = {"before": sorted(role.permissions), "after": perms}
            role.permissions = perms
    if new_name != role.name:
        if _name_taken(db, ctx.org_id, new_name, except_id=role.id):
            raise _err(409, "A role with this name already exists.")
        changes["name"] = {"before": role.name, "after": new_name}
        role.name = new_name
    if new_color != role.color:
        role.color = new_color
    if changes:
        audit.record(db, org_id=ctx.org_id, action="role.updated", entity_type="role", entity_id=role.id,
                     actor_type="user", actor_id=ctx.user_id, details=changes)
    return role


def delete_role(db: Session, ctx: RequestContext, role_id: int) -> None:
    role = db.scalar(select(Role).where(Role.org_id == ctx.org_id, Role.id == role_id))
    if role is None:
        raise _err(404, "Role not found")
    if role.is_default:
        raise _err(409, "The default role (given to people who join) can't be deleted.")
    _check_can_grant(ctx, set(role.permissions))
    # a deleted role can only be recreated with custom roles, so deleting needs them too
    from app.modules.plans import service as plans

    plans.require_feature(db, ctx.org_id, "custom_roles")
    members = db.scalar(select(func.count()).select_from(MemberRole).where(MemberRole.role_id == role.id)) or 0
    db.execute(delete(MemberRole).where(MemberRole.role_id == role.id))
    for invite in db.scalars(select(Invite).where(Invite.org_id == ctx.org_id)):
        if role.id in (invite.role_ids or []):
            invite.role_ids = [i for i in invite.role_ids if i != role.id]
    db.delete(role)
    audit.record(db, org_id=ctx.org_id, action="role.deleted", entity_type="role", entity_id=role_id,
                 actor_type="user", actor_id=ctx.user_id, details={"name": role.name, "members_affected": members})
