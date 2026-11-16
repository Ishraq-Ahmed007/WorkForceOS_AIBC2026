from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.deps import RequestContext, get_current_context, get_db
from app.modules.agents import service
from app.modules.agents.service import AgentDetail, AgentSummary

router = APIRouter(prefix="/api/agents", tags=["agents"])


@router.get("", response_model=list[AgentSummary])
def list_agents(ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    return service.list_agents(db, ctx)


@router.get("/{agent_id}", response_model=AgentDetail)
def get_agent(agent_id: int, ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    return service.get_agent(db, ctx, agent_id)
