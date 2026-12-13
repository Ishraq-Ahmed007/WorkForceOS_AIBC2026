import logging

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app import models  # noqa: F401  (registers all models)
from app.ai.service import get_ai_status
from app.config import get_settings
from app.core import permissions as P
from app.deps import SESSION_COOKIE, RequestContext, get_current_context, get_db
from app.modules.agents.router import router as agents_router
from app.modules.approvals.router import router as approvals_router
from app.modules.audit.router import router as audit_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.employees.router import router as employees_router
from app.modules.evaluations.router import router as evaluations_router
from app.modules.identity.models import Account
from app.modules.identity.router import router as auth_router
from app.modules.memory.router import router as memory_router
from app.modules.orgs.models import Organization, User
from app.modules.orgs.router import router as orgs_router
from app.modules.plans.router import router as plans_router
from app.modules.plans.service import plan_state
from app.modules.projects.router import router as projects_router
from app.modules.tasks.router import router as tasks_router
from app.modules.workspaces.router import router as workspaces_router

settings = get_settings()
logger = logging.getLogger("agentaxis")

app = FastAPI(title="AgentAxis AI API", version="0.2.0")

# The web app normally reaches the API through its own /api proxy (same origin).
# Direct cross-origin calls are allowed only from the configured web app origins.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_methods=["GET", "POST", "PATCH", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
    allow_credentials=True,
)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",  # browsers must not guess content types
    "X-Frame-Options": "DENY",  # the API is never embedded in a frame
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",  # responses can contain private data: never cache them
}
UNSAFE_METHODS = {"POST", "PUT", "PATCH", "DELETE"}


@app.middleware("http")
async def security_headers(request: Request, call_next):
    # Cross-site request forgery guard: a browser request that changes something
    # and carries the login cookie must come from the web app itself.
    origin = request.headers.get("origin")
    if (request.method in UNSAFE_METHODS and origin and SESSION_COOKIE in request.cookies
            and origin.rstrip("/") not in settings.allowed_origins):
        response = JSONResponse(status_code=403, content={"detail": "This request came from another website."})
    else:
        response = await call_next(request)
    for name, value in SECURITY_HEADERS.items():
        response.headers.setdefault(name, value)
    return response


@app.exception_handler(Exception)
async def unexpected_error(request: Request, exc: Exception) -> JSONResponse:
    """Never show internals to the client: full details go to the server log only."""
    logger.exception("Unexpected error on %s %s", request.method, request.url.path)
    return JSONResponse(status_code=500, headers=SECURITY_HEADERS,
                        content={"detail": "Something went wrong on the server. Nothing was saved; please try again."})

for r in (auth_router, workspaces_router, plans_router, dashboard_router, orgs_router, employees_router,
          agents_router, projects_router, tasks_router, approvals_router, evaluations_router, memory_router,
          audit_router):
    app.include_router(r)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "ai": get_ai_status().public_dict()}


@app.get("/api/ai/status")
def ai_status() -> dict:
    """Which AI provider is active and, if it is the built-in rules, why. Never includes keys."""
    return get_ai_status().public_dict()


@app.get("/api/me")
def me(ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)) -> dict:
    """The caller in the active workspace: membership, permissions, plan and AI status."""
    user = db.get(User, ctx.user_id)
    org = db.get(Organization, ctx.org_id)
    account = db.get(Account, ctx.account_id)
    status = get_ai_status()
    plan = plan_state(db, ctx.org_id).effective
    return {
        "user": {"id": user.id, "name": user.name, "email": account.email if account else None,
                 "employee_id": user.employee_id, "is_owner": user.is_owner,
                 "permissions": sorted(P.ALL if ctx.is_owner else ctx.permissions)},
        "organization": {"id": org.id, "name": org.name, "slug": org.slug, "industry_package": org.industry_package},
        "plan": {"key": plan.key, "name": plan.name, "features": dict(plan.features)},
        "demo_ai_mode": status.mode == "demo",
        "ai": status.public_dict(),
    }
