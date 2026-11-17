import logging

from fastapi import Depends, FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session

from app import models  # noqa: F401  (registers all models)
from app.ai.service import get_ai_status
from app.config import get_settings
from app.deps import RequestContext, get_current_context, get_db
from app.modules.agents.router import router as agents_router
from app.modules.approvals.router import router as approvals_router
from app.modules.audit.router import router as audit_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.employees.router import router as employees_router
from app.modules.evaluations.router import router as evaluations_router
from app.modules.memory.router import router as memory_router
from app.modules.orgs.models import Organization, User
from app.modules.orgs.router import router as orgs_router
from app.modules.projects.router import router as projects_router
from app.modules.tasks.router import router as tasks_router

settings = get_settings()
logger = logging.getLogger("workforceos")

app = FastAPI(title="WorkforceOS API", version="0.1.0")

# Only the frontend's origin, only the methods and headers the frontend uses, no cookies.
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "X-Demo-User"],
    allow_credentials=False,
)

SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",  # browsers must not guess content types
    "X-Frame-Options": "DENY",  # the API is never embedded in a frame
    "Referrer-Policy": "no-referrer",
    "Cache-Control": "no-store",  # responses can contain private data: never cache them
}


@app.middleware("http")
async def security_headers(request: Request, call_next):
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

for r in (dashboard_router, orgs_router, employees_router, agents_router, projects_router,
          tasks_router, approvals_router, evaluations_router, memory_router, audit_router):
    app.include_router(r)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "ai": get_ai_status().public_dict()}


@app.get("/api/ai/status")
def ai_status() -> dict:
    """Which AI provider is active and, in Demo AI mode, why. Never includes keys."""
    return get_ai_status().public_dict()


@app.get("/api/me")
def me(ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)) -> dict:
    user = db.get(User, ctx.user_id)
    org = db.get(Organization, ctx.org_id)
    status = get_ai_status()
    return {
        "user": {"id": user.id, "name": user.name, "role": user.role, "employee_id": user.employee_id},
        "organization": {"id": org.id, "name": org.name, "industry_package": org.industry_package},
        "demo_ai_mode": status.mode == "demo",
        "ai": status.public_dict(),
    }
