"""/api/plan: the workspace's plan, limits and usage; licence redemption."""
from datetime import datetime
from typing import Optional

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from app.core import permissions as P
from app.deps import RequestContext, get_current_context, get_db, require_permission
from app.modules.plans import service
from app.modules.plans.catalog import FEATURE_LABELS, LIMIT_LABELS, PLANS

router = APIRouter(prefix="/api", tags=["plans"])


class PlanOut(BaseModel):
    key: str
    name: str
    price_bdt_month: int
    summary: str
    limits: dict[str, Optional[int]]
    features: dict[str, bool]


class UsageOut(BaseModel):
    key: str
    label: str
    used: int
    limit: Optional[int]


class PlanStatusOut(BaseModel):
    plan: PlanOut  # what applies now
    subscribed_plan: str
    period_end: Optional[datetime]
    expired: bool
    usage: list[UsageOut]
    catalog: list[PlanOut]
    limit_labels: dict[str, str]
    feature_labels: dict[str, str]


class RedeemBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    code: str = Field(max_length=40)


def _plan_out(key: str) -> PlanOut:
    p = PLANS[key]
    return PlanOut(key=p.key, name=p.name, price_bdt_month=p.price_bdt_month, summary=p.summary,
                   limits=dict(p.limits), features=dict(p.features))


def status_for(db: Session, org_id: int) -> PlanStatusOut:
    state = service.plan_state(db, org_id)
    limits = state.effective.limits
    used = {
        "members": service.count_members(db, org_id),
        "active_projects": service.count_active_projects(db, org_id),
        "ai_actions_per_month": service.usage(db, org_id, "ai_actions_per_month"),
        "handovers_per_month": service.usage(db, org_id, "handovers_per_month"),
        "storage_mb": round(service.storage_used_bytes(db, org_id) / (1024 * 1024)),
    }
    return PlanStatusOut(
        plan=_plan_out(state.effective.key), subscribed_plan=state.subscribed.key, period_end=state.period_end,
        expired=state.expired,
        usage=[UsageOut(key=k, label=LIMIT_LABELS[k], used=used[k], limit=limits.get(k)) for k in LIMIT_LABELS],
        catalog=[_plan_out(k) for k in PLANS], limit_labels=LIMIT_LABELS, feature_labels=FEATURE_LABELS)


@router.get("/plan", response_model=PlanStatusOut)
def get_plan(ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    return status_for(db, ctx.org_id)


@router.post("/plan/redeem", response_model=PlanStatusOut)
def redeem(body: RedeemBody, ctx: RequestContext = Depends(require_permission(P.BILLING_MANAGE)),
           db: Session = Depends(get_db)):
    service.redeem_licence(db, ctx.org_id, body.code, ctx.user_id)
    db.commit()
    return status_for(db, ctx.org_id)
