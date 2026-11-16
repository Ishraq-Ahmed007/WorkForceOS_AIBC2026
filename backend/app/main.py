from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy.orm import Session

from app import models  # noqa: F401  (registers all models)
from app.config import get_settings
from app.deps import RequestContext, get_current_context, get_db
from app.modules.orgs.models import Organization, User

settings = get_settings()

app = FastAPI(title="WorkforceOS API", version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.frontend_origin],
    allow_methods=["*"],
    allow_headers=["*"],
)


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
