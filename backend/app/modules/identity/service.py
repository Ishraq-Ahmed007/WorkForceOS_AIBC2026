"""Accounts and sessions: register, log in, look up the session of a request, log out."""
import hashlib
import re
import secrets
import threading
import time
from collections import defaultdict, deque
from datetime import timedelta
from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.db import as_utc, utcnow
from app.modules.identity import passwords
from app.modules.identity.models import Account, AuthSession

SESSION_DAYS = 30
TOUCH_EVERY = timedelta(hours=1)  # how often last_seen/expiry are refreshed
EMAIL_RE = re.compile(r"^[^@\s]{1,64}@[^@\s]+\.[^@\s]{2,}$")


class AuthError(ValueError):
    """A plain-language reason shown to the user."""


def normalize_email(email: str) -> str:
    email = email.strip().lower()
    if len(email) > 254 or not EMAIL_RE.match(email):
        raise AuthError("Enter a valid email address.")
    return email


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


# --------------------------------------------------------------- rate limiting
class AttemptLimiter:
    """At most `limit` failures per key within `window` seconds (one server process)."""

    def __init__(self, limit: int, window: float):
        self.limit, self.window = limit, window
        self._hits: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def _trim(self, key: str, now: float) -> deque:
        q = self._hits[key]
        while q and now - q[0] > self.window:
            q.popleft()
        return q

    def blocked(self, key: str) -> bool:
        with self._lock:
            return len(self._trim(key, time.monotonic())) >= self.limit

    def fail(self, key: str) -> None:
        with self._lock:
            now = time.monotonic()
            self._trim(key, now).append(now)

    def reset(self, key: Optional[str] = None) -> None:
        with self._lock:
            if key is None:
                self._hits.clear()
            else:
                self._hits.pop(key, None)


login_limiter = AttemptLimiter(limit=10, window=15 * 60)
join_limiter = AttemptLimiter(limit=20, window=15 * 60)


# -------------------------------------------------------------------- accounts
def register(db: Session, email: str, password: str, display_name: str) -> Account:
    email = normalize_email(email)
    display_name = display_name.strip()
    if not 1 <= len(display_name) <= 100:
        raise AuthError("Enter your name (up to 100 characters).")
    try:
        passwords.check_strength(password)
    except ValueError as exc:
        raise AuthError(str(exc)) from exc
    if db.scalar(select(Account.id).where(Account.email == email)) is not None:
        raise AuthError("An account with this email already exists. Log in instead.")
    account = Account(email=email, password_hash=passwords.hash_password(password), display_name=display_name)
    db.add(account)
    db.flush()
    return account


def authenticate(db: Session, email: str, password: str) -> Account:
    try:
        email = normalize_email(email)
    except AuthError:
        passwords.burn_time(password)
        raise AuthError("Wrong email or password.")
    account = db.scalar(select(Account).where(Account.email == email))
    if account is None:
        passwords.burn_time(password)
        raise AuthError("Wrong email or password.")
    if not passwords.verify_password(password, account.password_hash) or not account.is_active:
        raise AuthError("Wrong email or password.")
    account.last_login_at = utcnow()
    return account


def change_password(db: Session, account: Account, current: str, new: str, keep_session_id: int) -> None:
    if not passwords.verify_password(current, account.password_hash):
        raise AuthError("Your current password is not correct.")
    try:
        passwords.check_strength(new)
    except ValueError as exc:
        raise AuthError(str(exc)) from exc
    account.password_hash = passwords.hash_password(new)
    # every other session of this account is logged out
    db.execute(update(AuthSession)
               .where(AuthSession.account_id == account.id, AuthSession.id != keep_session_id,
                      AuthSession.revoked_at.is_(None))
               .values(revoked_at=utcnow()))


# -------------------------------------------------------------------- sessions
def create_session(db: Session, account: Account, *, active_org_id: Optional[int] = None,
                   user_agent: str = "", token: Optional[str] = None) -> tuple[AuthSession, str]:
    """Returns the session and its secret token (shown once; only its hash is stored)."""
    token = token or secrets.token_urlsafe(32)
    now = utcnow()
    session = AuthSession(account_id=account.id, token_hash=hash_token(token), active_org_id=active_org_id,
                          expires_at=now + timedelta(days=SESSION_DAYS), last_seen_at=now,
                          user_agent=user_agent[:200])
    db.add(session)
    db.flush()
    return session, token


def find_session(db: Session, token: str) -> Optional[tuple[AuthSession, Account]]:
    """The live session for a token, or None (unknown, expired, revoked or inactive account)."""
    if not token or len(token) > 200:
        return None
    session = db.scalar(select(AuthSession).where(AuthSession.token_hash == hash_token(token)))
    if session is None or session.revoked_at is not None:
        return None
    now = utcnow()
    if as_utc(session.expires_at) <= now:
        return None
    account = db.get(Account, session.account_id)
    if account is None or not account.is_active:
        return None
    if now - as_utc(session.last_seen_at) > TOUCH_EVERY:  # sliding expiry, written at most hourly
        session.last_seen_at = now
        session.expires_at = now + timedelta(days=SESSION_DAYS)
        db.commit()
    return session, account


def revoke_session(db: Session, session: AuthSession) -> None:
    session.revoked_at = utcnow()
