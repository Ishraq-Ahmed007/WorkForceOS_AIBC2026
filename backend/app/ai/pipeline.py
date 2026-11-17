"""ProjectPipeline: the project workflow as explicit, named stages.

    plan -> allocate -> request_approval -> (awaiting_approval) -> execute -> evaluate -> remember

Each stage is a method taking and returning a PipelineState, so the
stages map 1:1 onto LangGraph nodes if we adopt LangGraph later. The
current stage is stored on Project.pipeline_stage, so the workflow
survives restarts and the approval pause is real.

Rules:
  * AI code only proposes; business services in app.modules save data.
  * Every stage runs in ONE database transaction: it commits only after
    everything (including audit entries) succeeded, otherwise it rolls back.

Implemented so far: plan (Day 2 M2), allocate (Day 2 M3), request_approval
(Day 2 M4), execute (Day 2 M5), evaluate (Day 3 M7), remember (Day 3 M8).
"""
from datetime import date
from typing import Optional

from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.ai import agent_runner
from app.ai.planner import plan_project, resolve_title
from app.ai.service import AIService
from app.deps import RequestContext
from app.industry.loader import load_industry_package
from app.core.scoping import get_scoped_or_404, scoped_select
from app.modules.allocation import service as allocation
from app.modules.approvals import service as approvals
from app.modules.audit import service as audit
from app.modules.evaluations import service as evaluations
from app.modules.memory import service as memory
from app.modules.orgs.models import Organization
from app.modules.projects import service as projects
from app.modules.projects.models import Project
from app.modules.projects.service import PLANNED_ACTION
from app.modules.tasks.models import Task

STAGES = ("plan", "allocate", "request_approval", "awaiting_approval", "execute", "evaluate", "remember", "done")


class PipelineState(BaseModel):
    project_id: int
    stage: str  # the NEXT stage to run
    task_ids: list[int] = []
    run_ids: list[int] = []  # agent runs started by the execute stage


class ProjectPipeline:
    def __init__(self, db: Session, ctx: RequestContext, ai: AIService):
        self.db, self.ctx, self.ai = db, ctx, ai

    def plan(self, *, goal_text: str, title: Optional[str] = None, deadline: Optional[date] = None) -> PipelineState:
        """Stage 1: goal text -> saved project with unassigned tasks."""
        db, ctx = self.db, self.ctx
        org = db.get(Organization, ctx.org_id)
        templates = load_industry_package(org.industry_package).task_templates
        org_skills = projects.org_skill_names(db, ctx)
        project_title = resolve_title(goal_text, title)

        # AI proposes (no database access inside).
        plan, provenance = plan_project(self.ai, goal_text=goal_text, title=project_title,
                                        org_skills=org_skills, templates=templates)
        try:
            # Business layer saves.
            project = projects.create_project_with_tasks(
                db, ctx, title=project_title, goal_text=goal_text, deadline=deadline, tasks=plan.tasks)
            project.pipeline_stage = "allocate"
            audit.record(db, org_id=ctx.org_id, actor_type="user", actor_id=ctx.user_id,
                         action="project.created", entity_type="project", entity_id=project.id,
                         details={"title": project_title})
            audit.record(db, org_id=ctx.org_id, actor_type="system", action=PLANNED_ACTION,
                         entity_type="project", entity_id=project.id,
                         details={"provenance": provenance, "summary": plan.summary,
                                  "task_count": len(plan.tasks)})
            db.commit()
        except Exception:
            db.rollback()
            raise

        task_ids = [t.id for t in projects.get_project_detail(db, ctx, project.id).tasks]
        return PipelineState(project_id=project.id, stage=project.pipeline_stage, task_ids=task_ids)

    def allocate(self, state: PipelineState) -> PipelineState:
        """Stage 2: rank candidates and save top-3 proposals. Nothing is assigned yet.

        Deterministic scoring (app/modules/allocation/engine.py); no AI involved.
        """
        db, ctx = self.db, self.ctx
        project = get_scoped_or_404(db, Project, state.project_id, ctx)
        try:
            allocation.run_allocation(db, ctx, project)
            db.commit()
        except Exception:
            db.rollback()
            raise
        return PipelineState(project_id=project.id, stage=project.pipeline_stage, task_ids=state.task_ids)

    def request_approval(self, state: PipelineState) -> PipelineState:
        """Stage 3: open a pending approval request and PAUSE (stage: awaiting_approval).

        The workflow resumes only when a manager approves (-> execute) or rejects
        (-> back to allocate) through app.modules.approvals.service.
        """
        db, ctx = self.db, self.ctx
        project = get_scoped_or_404(db, Project, state.project_id, ctx)
        try:
            approvals.request_approval(db, ctx, project)
            db.commit()
        except Exception:
            db.rollback()
            raise
        return PipelineState(project_id=project.id, stage=project.pipeline_stage, task_ids=state.task_ids)

    def execute(self, state: PipelineState) -> PipelineState:
        """Stage 4: run every AI-agent task that is ready (assigned to an agent, status "todo").

        Each task is one recorded AgentRun through permission-checked tools
        (app/ai/agent_runner.py). Human tasks are untouched; people work on them
        themselves. The project stays in "execute" until its tasks are reviewed.
        """
        db, ctx = self.db, self.ctx
        project = get_scoped_or_404(db, Project, state.project_id, ctx)
        if project.pipeline_stage != "execute":
            raise agent_runner.AgentRunNotAllowed("Agents can only start after a manager has approved the assignments")
        ready = [t.id for t in db.scalars(
            scoped_select(Task, ctx)
            .where(Task.project_id == project.id, Task.assignee_type == "agent", Task.status == "todo")
            .order_by(Task.id))]
        run_ids = []
        for task_id in ready:
            try:
                run_ids.append(agent_runner.run_agent_task(db, ctx, self.ai, task_id).id)
            except agent_runner.AgentRunNotAllowed:
                continue  # e.g. the agent was paused, or someone else just started this task
        return PipelineState(project_id=project.id, stage=project.pipeline_stage,
                             task_ids=state.task_ids, run_ids=run_ids)

    # Later milestones -----------------------------------------------------

    def evaluate(self, state: PipelineState) -> PipelineState:
        """Stage 5: evidence-based, task-specific evaluations (app/modules/evaluations).

        Normally this happens per task, inside the transaction that accepts the task
        (tasks/workflow.py). Calling the stage fills in any done task of the project
        that has no evaluation yet. Deterministic rules; no AI involved.
        """
        db, ctx = self.db, self.ctx
        project = get_scoped_or_404(db, Project, state.project_id, ctx)
        try:
            for task in db.scalars(scoped_select(Task, ctx).where(
                    Task.project_id == project.id, Task.status == "done", Task.assignee_type.is_not(None))):
                evaluations.generate_for_task(db, ctx, task)
            db.commit()
        except Exception:
            db.rollback()
            raise
        return PipelineState(project_id=project.id, stage=project.pipeline_stage, task_ids=state.task_ids)

    def remember(self, state: PipelineState) -> PipelineState:
        """Stage 6: accepted work becomes organizational lessons (app/modules/memory).

        Normally this happens per task, inside the transaction that accepts it
        (tasks/workflow.py). Calling the stage fills in any done task of the
        project that has no lesson yet. One lesson per task (database-enforced).
        """
        db, ctx = self.db, self.ctx
        project = get_scoped_or_404(db, Project, state.project_id, ctx)
        try:
            for task in db.scalars(scoped_select(Task, ctx).where(
                    Task.project_id == project.id, Task.status == "done", Task.assignee_type.is_not(None))):
                memory.create_lesson_for_task(db, ctx, task)
            db.commit()
        except Exception:
            db.rollback()
            raise
        return PipelineState(project_id=project.id, stage=project.pipeline_stage, task_ids=state.task_ids)
