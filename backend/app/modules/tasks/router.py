from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.ai import agent_runner
from app.ai.service import AIService
from app.deps import RequestContext, get_db, require_manager
from app.modules.projects.router import provide_ai_service
from app.modules.tasks.service import AgentRunOut, run_out

router = APIRouter(prefix="/api/tasks", tags=["tasks"])


@router.post("/{task_id}/run-agent", response_model=AgentRunOut)
def run_agent(
    task_id: int,
    ctx: RequestContext = Depends(require_manager),  # managers only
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
