"""Plan enforcement: limits, monthly usage and licence redemption.

Every limit is checked on the server. A refused action answers HTTP 402
("Payment Required") with a plain message, and nothing is saved.
"""
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Optional

from fastapi import HTTPException
from sqlalchemy import func, insert, select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import as_utc, utcnow
from app.modules.audit import service as audit
from app.modules.identity.service import hash_token
from app.modules.plans.catalog import FEATURE_LABELS, FREE, LIMIT_LABELS, PLANS, Plan
from app.modules.plans.models import Licence, Subscription, UsageCounter

PAYMENT_REQUIRED = 402
MONTH_DAYS = 30


@dataclass(frozen=True)
class AllowanceResult:
    """A checked monthly allowance: always returns a plain reason, never raises."""

    allowed: bool
    message: str


@dataclass(frozen=True)
class PlanState:
    subscribed: Plan  # what the workspace bought
    effective: Plan  # what applies now (Free once a paid plan has expired)
    period_end: Optional[datetime]
    expired: bool
    source: str


def period_now() -> str:
    return utcnow().strftime("%Y-%m")


def start_free_plan(db: Session, org_id: int) -> Subscription:
    sub = db.scalar(select(Subscription).where(Subscription.org_id == org_id))
    if sub is None:
        sub = Subscription(org_id=org_id, plan="free", period_end=None, source="free")
        db.add(sub)
        db.flush()
    return sub


def plan_state(db: Session, org_id: int) -> PlanState:
    sub = db.scalar(select(Subscription).where(Subscription.org_id == org_id))
    if sub is None:
        return PlanState(FREE, FREE, None, False, "free")
    plan = PLANS.get(sub.plan, FREE)
    end = as_utc(sub.period_end)
    expired = end is not None and end <= utcnow()
    return PlanState(plan, FREE if expired else plan, end, expired, sub.source)


def _refuse(message: str) -> HTTPException:
    return HTTPException(PAYMENT_REQUIRED, message + " Upgrade your plan in Settings → Plan to continue.")


def require_feature(db: Session, org_id: int, feature: str) -> None:
    state = plan_state(db, org_id)
    if not state.effective.features.get(feature, False):
        raise _refuse(f"{FEATURE_LABELS.get(feature, feature)} isn't included in the {state.effective.name} plan.")


def limit_of(db: Session, org_id: int, key: str) -> Optional[int]:
    if key == "ai_actions_per_month":
        settings = get_settings()
        by_plan = {"free": settings.ai_allowance_free, "pro": settings.ai_allowance_pro,
                   "business": settings.ai_allowance_business}
        return by_plan.get(plan_state(db, org_id).effective.key, settings.ai_allowance_free)
    return plan_state(db, org_id).effective.limits.get(key)


# ---------------------------------------------------------------- counts
def count_members(db: Session, org_id: int) -> int:
    from app.modules.orgs.models import User

    return db.scalar(select(func.count()).select_from(User).where(User.org_id == org_id,
                                                                  User.status == "active")) or 0


def count_active_projects(db: Session, org_id: int) -> int:
    from app.modules.projects.models import Project

    return db.scalar(select(func.count()).select_from(Project).where(Project.org_id == org_id,
                                                                     Project.status == "active")) or 0


def storage_used_bytes(db: Session, org_id: int) -> int:
    try:
        from app.modules.files.models import TaskFile
    except ImportError:  # files arrive in a later milestone
        return 0
    return db.scalar(select(func.coalesce(func.sum(TaskFile.size_bytes), 0)).where(TaskFile.org_id == org_id)) or 0


def check_can_add_members(db: Session, org_id: int, adding: int = 1) -> None:
    limit = limit_of(db, org_id, "members")
    if limit is not None and count_members(db, org_id) + adding > limit:
        raise _refuse(f"This workspace has reached its limit of {limit} members.")


def check_can_add_project(db: Session, org_id: int) -> None:
    limit = limit_of(db, org_id, "active_projects")
    if limit is not None and count_active_projects(db, org_id) + 1 > limit:
        raise _refuse(f"This workspace has reached its limit of {limit} active projects. "
                      "Finish a project or upgrade.")


def check_storage(db: Session, org_id: int, adding_bytes: int) -> None:
    limit_mb = limit_of(db, org_id, "storage_mb")
    if limit_mb is not None and storage_used_bytes(db, org_id) + adding_bytes > limit_mb * 1024 * 1024:
        raise _refuse(f"This workspace has used its {limit_mb} MB of file storage.")


# ---------------------------------------------------------- monthly usage
def usage(db: Session, org_id: int, metric: str, period: Optional[str] = None) -> int:
    return db.scalar(select(UsageCounter.count).where(
        UsageCounter.org_id == org_id, UsageCounter.metric == metric,
        UsageCounter.period == (period or period_now()))) or 0


def consume(db: Session, org_id: int, metric: str, amount: int = 1) -> None:
    """Use `amount` of a monthly allowance (metric = a limit key ending in _per_month).

    Atomic: the increment only happens while the result stays within the limit,
    so two simultaneous requests can't both use the last unit.
    """
    limit = limit_of(db, org_id, metric)
    period = period_now()
    exists = db.scalar(select(UsageCounter.id).where(UsageCounter.org_id == org_id, UsageCounter.metric == metric,
                                                     UsageCounter.period == period))
    if exists is None:  # create the month's row; a concurrent creator is ignored, not an error
        values = dict(org_id=org_id, metric=metric, period=period, count=0, created_at=utcnow())
        if db.get_bind().dialect.name == "postgresql":  # pragma: no cover - SQLite in this phase
            from sqlalchemy.dialects.postgresql import insert as pg_insert

            db.execute(pg_insert(UsageCounter).values(**values).on_conflict_do_nothing())
        else:
            db.execute(insert(UsageCounter).values(**values).prefix_with("OR IGNORE"))
    q = update(UsageCounter).where(UsageCounter.org_id == org_id, UsageCounter.metric == metric,
                                   UsageCounter.period == period)
    if limit is not None:
        q = q.where(UsageCounter.count + amount <= limit)
    if db.execute(q.values(count=UsageCounter.count + amount)).rowcount != 1:
        raise _refuse(f"This workspace has used all {limit} {LIMIT_LABELS.get(metric, metric).lower()}.")


def ai_actions_left(db: Session, org_id: int) -> bool:
    """Whether an AI action is still available this month. Reads only: `try_consume_ai` spends one."""
    limit = limit_of(db, org_id, "ai_actions_per_month")
    return limit is None or usage(db, org_id, "ai_actions_per_month") < limit


def try_consume_ai(db: Session, org_id: int) -> AllowanceResult:
    """Spend one AI action, or return a plain reason to use the rules fallback.

    Unlike `consume`, exhaustion is not an error: the caller still answers with
    deterministic rules and says why. The increment is atomic, like `consume`.
    """
    metric = "ai_actions_per_month"
    limit = limit_of(db, org_id, metric)
    period = period_now()
    exists = db.scalar(select(UsageCounter.id).where(UsageCounter.org_id == org_id, UsageCounter.metric == metric,
                                                     UsageCounter.period == period))
    if exists is None:
        values = dict(org_id=org_id, metric=metric, period=period, count=0, created_at=utcnow())
        if db.get_bind().dialect.name == "postgresql":  # pragma: no cover - SQLite in this phase
            from sqlalchemy.dialects.postgresql import insert as pg_insert

            db.execute(pg_insert(UsageCounter).values(**values).on_conflict_do_nothing())
        else:
            db.execute(insert(UsageCounter).values(**values).prefix_with("OR IGNORE"))
    q = update(UsageCounter).where(UsageCounter.org_id == org_id, UsageCounter.metric == metric,
                                   UsageCounter.period == period, UsageCounter.count + 1 <= limit)
    if db.execute(q.values(count=UsageCounter.count + 1)).rowcount != 1:
        return AllowanceResult(False, f"This workspace has used all {limit} AI actions this month; "
                                      "built-in rules were used instead.")
    return AllowanceResult(True, "")


# --------------------------------------------------------------- licences
class LicenceError(ValueError):
    pass


def issue_licence(db: Session, plan: str, months: int, note: str = "") -> tuple[Licence, str]:
    """Operator tool (command line): returns the licence and its code (shown once)."""
    if plan not in PLANS or plan == "free":
        raise LicenceError(f"Unknown paid plan {plan!r}. Choose one of: "
                           + ", ".join(k for k in PLANS if k != "free"))
    if not 1 <= months <= 36:
        raise LicenceError("A licence lasts 1 to 36 months.")
    from app.modules.workspaces.service import generate_code

    code = generate_code().replace("AXS-", "LIC-", 1)
    lic = Licence(code_hash=hash_token(code), code_hint=code[-4:], plan=plan, months=months, note=note[:120])
    db.add(lic)
    db.flush()
    return lic, code


def normalize_licence(code: str) -> str:
    import re

    raw = re.sub(r"[^A-Za-z0-9]", "", code).upper()
    raw = raw[3:] if raw.startswith("LIC") else raw
    if len(raw) != 16:
        return ""
    return "LIC-" + "-".join(raw[i:i + 4] for i in range(0, 16, 4))


def redeem_licence(db: Session, org_id: int, code: str, actor_user_id: int) -> PlanState:
    normalized = normalize_licence(code)
    lic = db.scalar(select(Licence).where(Licence.code_hash == hash_token(normalized))) if normalized else None
    if lic is None or lic.redeemed_at is not None:
        raise HTTPException(404, "This licence code isn't valid or was already used.")
    claimed = db.execute(update(Licence).where(Licence.id == lic.id, Licence.redeemed_at.is_(None))
                         .values(redeemed_at=utcnow(), redeemed_org_id=org_id)).rowcount
    if claimed != 1:
        raise HTTPException(409, "This licence code was just used.")
    sub = start_free_plan(db, org_id)
    now = utcnow()
    current_end = as_utc(sub.period_end)
    # the same plan, still running: add the months to the end; otherwise start now
    start = current_end if (sub.plan == lic.plan and current_end and current_end > now) else now
    sub.plan, sub.source = lic.plan, "licence"
    sub.period_end = start + timedelta(days=MONTH_DAYS * lic.months)
    audit.record(db, org_id=org_id, action="plan.licence_redeemed", entity_type="organization", entity_id=org_id,
                 actor_type="user", actor_id=actor_user_id,
                 details={"plan": lic.plan, "months": lic.months, "hint": lic.code_hint,
                          "period_end": sub.period_end.isoformat()})
    db.flush()
    return plan_state(db, org_id)
