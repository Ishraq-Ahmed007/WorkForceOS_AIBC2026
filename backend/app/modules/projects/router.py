from typing import Callable, TypeVar

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core import permissions as P
from app.deps import RequestContext, get_current_context, get_db, require_permission
from app.modules.allocation.service import (
    AllocationNotAllowed,
    ProjectProposalsOut,
    get_project_proposals,
    run_allocation,
)
from app.modules.projects import service
from app.modules.projects.models import Project
from app.modules.projects.schemas import ProjectCreate, ProjectDetail, ProjectSummary, TaskCreate
from app.modules.projects.service import ProjectConflict, ProjectInvalid

router = APIRouter(prefix="/api/projects", tags=["projects"])

T = TypeVar("T")


def _commit(db: Session, action: Callable[[], T]) -> T:
    """Run one change as a single transaction: commit everything or nothing."""
    try:
        result = action()
        db.commit()
        return result
    except (ProjectConflict, AllocationNotAllowed) as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except ProjectInvalid as exc:
        db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except Exception:
        db.rollback()
        raise


@router.post("", response_model=ProjectDetail, status_code=status.HTTP_201_CREATED)
def create_project(
    body: ProjectCreate,
    ctx: RequestContext = Depends(require_permission(P.PROJECTS_MANAGE)),
    db: Session = Depends(get_db),
):
    """Create an empty project. Tasks are added next, then people are suggested and assigned."""
    from app.modules.plans.service import check_can_add_project

    check_can_add_project(db, ctx.org_id)  # 402 when the plan's active-project limit is reached
    project = _commit(db, lambda: service.create_project(db, ctx, body))
    return service.get_project_detail(db, ctx, project.id)


@router.get("", response_model=list[ProjectSummary])
def list_projects(ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    return service.list_projects(db, ctx)


@router.get("/{project_id}", response_model=ProjectDetail)
def get_project(project_id: int, ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    return service.get_project_detail(db, ctx, project_id)


@router.post("/{project_id}/tasks", response_model=ProjectDetail, status_code=status.HTTP_201_CREATED)
def add_task(
    project_id: int,
    body: TaskCreate,
    ctx: RequestContext = Depends(require_permission(P.PROJECTS_MANAGE)),
    db: Session = Depends(get_db),
):
    """Add an unassigned task to the project."""
    _commit(db, lambda: service.add_task(db, ctx, project_id, body))
    return service.get_project_detail(db, ctx, project_id)


@router.get("/{project_id}/proposals", response_model=ProjectProposalsOut)
def get_proposals(project_id: int, ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    """Ranked, explained suggestions of who could do each task."""
    return get_project_proposals(db, ctx, project_id)


@router.post("/{project_id}/allocate", response_model=ProjectProposalsOut)
def suggest_people(
    project_id: int,
    ctx: RequestContext = Depends(require_permission(P.PROJECTS_MANAGE)),
    db: Session = Depends(get_db),
):
    """(Re)compute the suggestions for every unassigned task, e.g. after workloads changed."""
    project = service.get_project_detail(db, ctx, project_id)  # 404 for other workspaces / unknown ids
    _commit(db, lambda: run_allocation(db, ctx, db.get(Project, project.id)))
    return get_project_proposals(db, ctx, project_id)
