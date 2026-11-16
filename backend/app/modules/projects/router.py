from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.ai.pipeline import ProjectPipeline
from app.ai.planner import PlanValidationError
from app.ai.service import AIService, AIUnavailable, get_ai_service
from app.deps import RequestContext, get_current_context, get_db, require_manager
from app.modules.projects import service
from app.modules.projects.schemas import ProjectCreate, ProjectDetail, ProjectSummary

router = APIRouter(prefix="/api/projects", tags=["projects"])


def provide_ai_service() -> AIService:
    """Dependency so tests can substitute a fake provider."""
    return get_ai_service()


@router.post("", response_model=ProjectDetail, status_code=status.HTTP_201_CREATED)
def create_project(
    body: ProjectCreate,
    ctx: RequestContext = Depends(require_manager),  # managers only
    db: Session = Depends(get_db),
    ai: AIService = Depends(provide_ai_service),
):
    """Plan a new project from a natural-language goal. Tasks are created UNASSIGNED."""
    pipeline = ProjectPipeline(db, ctx, ai)
    try:
        state = pipeline.plan(goal_text=body.goal_text, title=body.title, deadline=body.deadline)
    except (AIUnavailable, PlanValidationError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Could not plan this project: {exc}") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "No industry package found for this organization") from exc
    return service.get_project_detail(db, ctx, state.project_id)


@router.get("", response_model=list[ProjectSummary])
def list_projects(ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    return service.list_projects(db, ctx)


@router.get("/{project_id}", response_model=ProjectDetail)
def get_project(project_id: int, ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    return service.get_project_detail(db, ctx, project_id)
