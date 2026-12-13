from datetime import datetime
from typing import Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.ai import agent_runner
from app.ai.service import AIService
from app.core import permissions as P
from app.deps import RequestContext, get_current_context, get_db, require_permission
from app.modules.projects.models import Project
from app.modules.projects.router import provide_ai_service
from app.modules.tasks import workflow
from app.modules.tasks.models import Task
from app.modules.tasks.service import AgentRunOut, TaskBoardItem, list_tasks, run_out
from app.modules.tasks.workflow import ReviewBody, SubmitBody, WorkflowConflict, WorkflowForbidden, WorkflowInvalid

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


class TaskStateOut(BaseModel):
    id: int
    project_id: int
    status: str
    rework_count: int
    completed_at: Optional[datetime]
    project_status: str  # "completed" once every task of the project is done


@router.get("", response_model=list[TaskBoardItem])
def task_board(mine: bool = False, ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    """Tasks of the caller's organization for the task board. `mine=true` shows only the caller's own."""
    return list_tasks(db, ctx, mine)


def _apply(db: Session, action: Callable[[], Task]) -> TaskStateOut:
    """Run one workflow step as a single transaction: commit everything or nothing."""
    try:
        task = action()
        db.commit()
    except WorkflowConflict as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except WorkflowForbidden as exc:
        db.rollback()
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    except WorkflowInvalid as exc:
        db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except Exception:
        db.rollback()
        raise
    project = db.get(Project, task.project_id)
    return TaskStateOut(id=task.id, project_id=task.project_id, status=task.status, rework_count=task.rework_count,
                        completed_at=task.completed_at, project_status=project.status)


@router.post("/{task_id}/start", response_model=TaskStateOut)
def start(task_id: int, ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    """Start working on a task (the assignee, or a manager on their behalf)."""
    return _apply(db, lambda: workflow.start_task(db, ctx, task_id))


@router.post("/{task_id}/submit", response_model=TaskStateOut)
def submit(task_id: int, body: SubmitBody, ctx: RequestContext = Depends(get_current_context),
           db: Session = Depends(get_db)):
    """Hand finished work over for review, with an optional note."""
    return _apply(db, lambda: workflow.submit_task(db, ctx, task_id, body))


@router.post("/{task_id}/review", response_model=TaskStateOut)
def review(task_id: int, body: ReviewBody, ctx: RequestContext = Depends(require_permission(P.TASKS_REVIEW)),
           db: Session = Depends(get_db)):
    """Accept the work (task becomes done) or send it back for rework. Never your own work."""
    return _apply(db, lambda: workflow.review_task(db, ctx, task_id, body))


@router.post("/{task_id}/run-agent", response_model=AgentRunOut)
def run_agent(
    task_id: int,
    ctx: RequestContext = Depends(require_permission(P.PROJECTS_MANAGE)),
    db: Session = Depends(get_db),
    ai: AIService = Depends(provide_ai_service),
):
    """Let the AI agent assigned to this task do its work through permission-checked tools.

    Returns the recorded run. A run that failed is still returned (status "failed" with the
    reason): its changes were rolled back and the task is back in "todo".
    """
    try:
        run = agent_runner.run_agent_task(db, ctx, ai, task_id)
    except agent_runner.AgentRunNotAllowed as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return run_out(db, ctx, run)
