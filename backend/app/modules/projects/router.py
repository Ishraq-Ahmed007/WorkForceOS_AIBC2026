from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.ai.agent_runner import AgentRunNotAllowed
from app.ai.pipeline import PipelineState, ProjectPipeline
from app.ai.planner import PlanValidationError
from app.ai.service import AIService, AIUnavailable, get_ai_service
from app.core import permissions as P
from app.deps import RequestContext, get_current_context, get_db, require_permission
from app.modules.agents.models import AgentRun
from app.modules.allocation.service import AllocationNotAllowed, ProjectProposalsOut, get_project_proposals
from app.modules.approvals import service as approvals
from app.modules.approvals.service import ApprovalConflict, ApprovalInvalid, ApproveBody, RejectBody
from app.modules.projects import service
from app.modules.projects.schemas import ProjectCreate, ProjectDetail, ProjectSummary
from app.modules.tasks.service import AgentRunOut, run_out

router = APIRouter(prefix="/api/projects", tags=["projects"])


def provide_ai_service() -> AIService:
    """Dependency so tests can substitute a fake provider."""
    return get_ai_service()


@router.post("", response_model=ProjectDetail, status_code=status.HTTP_201_CREATED)
def create_project(
    body: ProjectCreate,
    ctx: RequestContext = Depends(require_permission(P.PROJECTS_MANAGE)),
    db: Session = Depends(get_db),
    ai: AIService = Depends(provide_ai_service),
):
    """Plan a new project from a natural-language goal, recommend assignees, then wait for approval.

    Runs the `plan`, `allocate` and `request_approval` stages, each in its own
    transaction. Tasks stay UNASSIGNED until a manager approves.
    """
    from app.modules.plans.service import check_can_add_project

    check_can_add_project(db, ctx.org_id)  # 402 when the plan's active-project limit is reached
    pipeline = ProjectPipeline(db, ctx, ai)
    try:
        state = pipeline.plan(goal_text=body.goal_text, title=body.title, deadline=body.deadline)
    except (AIUnavailable, PlanValidationError) as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, f"Could not plan this project: {exc}") from exc
    except FileNotFoundError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "No industry package found for this organization") from exc
    pipeline.request_approval(pipeline.allocate(state))
    return service.get_project_detail(db, ctx, state.project_id)


@router.get("", response_model=list[ProjectSummary])
def list_projects(ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    return service.list_projects(db, ctx)


@router.get("/{project_id}", response_model=ProjectDetail)
def get_project(project_id: int, ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    return service.get_project_detail(db, ctx, project_id)


@router.get("/{project_id}/proposals", response_model=ProjectProposalsOut)
def get_proposals(project_id: int, ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    """Ranked, explained assignment recommendations per task, plus the approval status."""
    return get_project_proposals(db, ctx, project_id)


@router.post("/{project_id}/allocate", response_model=ProjectProposalsOut)
def reallocate(
    project_id: int,
    ctx: RequestContext = Depends(require_permission(P.PROJECTS_MANAGE)),
    db: Session = Depends(get_db),
    ai: AIService = Depends(provide_ai_service),
):
    """Re-run the recommendations (e.g. after availability changed or a rejection).

    Allowed until the assignments are approved. A pending approval request is
    superseded and a new one is opened, so an outdated view can't be approved.
    """
    service.get_project_detail(db, ctx, project_id)  # 404 for other orgs / unknown ids
    pipeline = ProjectPipeline(db, ctx, ai)
    try:
        state = pipeline.allocate(PipelineState(project_id=project_id, stage="allocate"))
    except AllocationNotAllowed as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    pipeline.request_approval(state)
    return get_project_proposals(db, ctx, project_id)


class ExecuteOut(BaseModel):
    started: int
    runs: list[AgentRunOut]


@router.post("/{project_id}/execute", response_model=ExecuteOut)
def execute_agent_tasks(
    project_id: int,
    ctx: RequestContext = Depends(require_permission(P.PROJECTS_MANAGE)),
    db: Session = Depends(get_db),
    ai: AIService = Depends(provide_ai_service),
):
    """Run every AI-agent task of this project that is ready (assigned to an agent, status "todo")."""
    service.get_project_detail(db, ctx, project_id)  # 404 for other orgs / unknown ids
    try:
        state = ProjectPipeline(db, ctx, ai).execute(PipelineState(project_id=project_id, stage="execute"))
    except AgentRunNotAllowed as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    runs = [run_out(db, ctx, db.get(AgentRun, run_id)) for run_id in state.run_ids]
    return ExecuteOut(started=len(runs), runs=runs)


def _decide(db: Session, action) -> None:
    """Run one approval decision as a single transaction: commit everything or nothing."""
    try:
        action()
        db.commit()
    except ApprovalConflict as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except ApprovalInvalid as exc:
        db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except Exception:
        db.rollback()
        raise


@router.post("/{project_id}/approve", response_model=ProjectDetail)
def approve_assignments(
    project_id: int,
    body: ApproveBody,
    ctx: RequestContext = Depends(require_permission(P.PROJECTS_MANAGE)),
    db: Session = Depends(get_db),
):
    """Approve the reviewed recommendations (optionally overriding some). Assigns the tasks."""
    _decide(db, lambda: approvals.approve(db, ctx, project_id, body))
    return service.get_project_detail(db, ctx, project_id)


@router.post("/{project_id}/reject", response_model=ProjectDetail)
def reject_assignments(
    project_id: int,
    body: RejectBody,
    ctx: RequestContext = Depends(require_permission(P.PROJECTS_MANAGE)),
    db: Session = Depends(get_db),
):
    """Decline all recommendations. Nothing is assigned; recommendations can be re-run."""
    _decide(db, lambda: approvals.reject(db, ctx, project_id, body))
    return service.get_project_detail(db, ctx, project_id)
