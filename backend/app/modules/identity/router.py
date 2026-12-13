"""/api/auth: sign up, log in, log out, who am I, change password."""
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.config import get_settings
from app.deps import SESSION_COOKIE, AuthInfo, get_auth, get_db
from app.modules.identity import service
from app.modules.identity.models import Account
from app.modules.identity.service import AuthError, login_limiter

router = APIRouter(prefix="/api/auth", tags=["auth"])


class RegisterBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)
    name: str = Field(max_length=100)


class LoginBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    email: str = Field(max_length=254)
    password: str = Field(max_length=200)


class PasswordBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    current_password: str = Field(max_length=200)
    new_password: str = Field(max_length=200)


class AccountOut(BaseModel):
    id: int
    email: str
    name: str


class WorkspaceSummary(BaseModel):
    id: int
    name: str
    slug: Optional[str]
    is_owner: bool
    member_id: int
    plan: str


class SessionOut(BaseModel):
    account: AccountOut
    workspaces: list[WorkspaceSummary]
    active_workspace_id: Optional[int]


def set_session_cookie(response: Response, token: str) -> None:
    response.set_cookie(SESSION_COOKIE, token, httponly=True, samesite="lax", path="/",
                        secure=get_settings().cookie_secure, max_age=service.SESSION_DAYS * 24 * 3600)


def session_out(db: Session, account: Account, active_org_id: Optional[int]) -> SessionOut:
    from app.modules.plans.service import plan_state
    from app.modules.workspaces.service import memberships

    rows = memberships(db, account.id)
    ids = {org.id for _, org in rows}
    return SessionOut(
        account=AccountOut(id=account.id, email=account.email, name=account.display_name),
        workspaces=[WorkspaceSummary(id=org.id, name=org.name, slug=org.slug, is_owner=member.is_owner,
                                     member_id=member.id, plan=plan_state(db, org.id).effective.key)
                    for member, org in rows],
        active_workspace_id=active_org_id if active_org_id in ids else None,
    )


def _client_key(request: Request, email: str) -> str:
    return f"{request.client.host if request.client else '?'}|{email.strip().lower()}"


@router.post("/register", response_model=SessionOut, status_code=201)
def register(body: RegisterBody, request: Request, response: Response, db: Session = Depends(get_db)):
    try:
        account = service.register(db, body.email, body.password, body.name)
    except AuthError as exc:
        raise HTTPException(422, str(exc)) from exc
    _, token = service.create_session(db, account, user_agent=request.headers.get("user-agent", ""))
    db.commit()
    set_session_cookie(response, token)
    return session_out(db, account, None)


@router.post("/login", response_model=SessionOut)
def login(body: LoginBody, request: Request, response: Response, db: Session = Depends(get_db)):
    key = _client_key(request, body.email)
    if login_limiter.blocked(key):
        raise HTTPException(429, "Too many failed attempts. Wait 15 minutes and try again.")
    try:
        account = service.authenticate(db, body.email, body.password)
    except AuthError as exc:
        login_limiter.fail(key)
        raise HTTPException(401, str(exc)) from exc
    login_limiter.reset(key)
    from app.modules.workspaces.service import memberships

    rows = memberships(db, account.id)
    active = rows[0][1].id if len(rows) == 1 else None  # one workspace: open it straight away
    _, token = service.create_session(db, account, active_org_id=active,
                                      user_agent=request.headers.get("user-agent", ""))
    db.commit()
    set_session_cookie(response, token)
    return session_out(db, account, active)


@router.post("/logout", status_code=204)
def logout(response: Response, auth: AuthInfo = Depends(get_auth), db: Session = Depends(get_db)):
    service.revoke_session(db, auth.session)
    db.commit()
    response.delete_cookie(SESSION_COOKIE, path="/")


@router.get("/me", response_model=SessionOut)
def me(auth: AuthInfo = Depends(get_auth), db: Session = Depends(get_db)):
    return session_out(db, auth.account, auth.session.active_org_id)


@router.post("/password", status_code=204)
def change_password(body: PasswordBody, auth: AuthInfo = Depends(get_auth), db: Session = Depends(get_db)):
    try:
        service.change_password(db, auth.account, body.current_password, body.new_password, auth.session.id)
    except AuthError as exc:
        raise HTTPException(422, str(exc)) from exc
    db.commit()
