from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app import models  # noqa: F401  (registers all models)
from app.config import get_settings
from app.deps import RequestContext, get_current_context, get_db
from app.modules.agents.router import router as agents_router
from app.modules.dashboard.router import router as dashboard_router
from app.modules.employees.router import router as employees_router
from app.modules.orgs.models import Organization, User
from app.modules.orgs.router import router as orgs_router

settings = get_settings()

app = FastAPI(title="WorkforceOS API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (dashboard_router, orgs_router, employees_router, agents_router):
    app.include_router(r)


@app.get("/api/health")
def health() -> dict:
    return {"status": "ok", "llm_provider": settings.llm_provider}


@app.get("/api/me")
def me(ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)) -> dict:
    user = db.get(User, ctx.user_id)
    org = db.get(Organization, ctx.org_id)
    return {
        "user": {"id": user.id, "name": user.name, "role": user.role, "employee_id": user.employee_id},
        "organization": {"id": org.id, "name": org.name, "industry_package": org.industry_package},
        "demo_ai_mode": settings.llm_provider == "demo",
    }
