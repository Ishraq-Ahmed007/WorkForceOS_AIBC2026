"""Matching business logic: load the workspace's people, run the engine, save suggestions.

Rules:
  * Only people from the caller's workspace are ever considered.
  * Suggestions are RECOMMENDATIONS. Tasks are never assigned here; a manager
    chooses who gets each task (tasks.workflow.assign_task).
  * Re-running replaces the still-undecided ("proposed") suggestions of the
    project's unassigned tasks.
  * Functions add/flush only; the router commits (one transaction).
"""
from typing import Optional

from pydantic import BaseModel
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.core.scoping import get_scoped_or_404, scoped_select
from app.deps import RequestContext
from app.modules.allocation import engine
from app.modules.audit import service as audit
from app.modules.audit.models import AuditLog
from app.modules.employees.models import Employee
from app.modules.employees.service import open_hours_by_employee, skills_by_employee
from app.modules.memory.lessons import takeaways
from app.modules.memory.models import MemoryItem
from app.modules.projects.models import Project
from app.modules.tasks.models import AssignmentProposal, Task

ALLOCATED_ACTION = "project.allocated"
EXPLANATION_SOURCE = "Fixed template built from the score breakdown (deterministic, no AI)"


class AllocationNotAllowed(RuntimeError):
    pass


# ---------------------------------------------------------------- loading
def load_candidates(db: Session, ctx: RequestContext) -> list[engine.Candidate]:
    """The people of the caller's workspace, with only the fields the engine may use."""
    skills = skills_by_employee(db, ctx.org_id)
    open_hours = open_hours_by_employee(db, ctx.org_id)
    return [
        engine.Candidate(
            id=e.id, name=e.name,
            skills={s.name.lower(): s.level for s in skills.get(e.id, [])},
            availability=e.availability, capacity_hours=float(e.weekly_capacity_hours),
            open_hours=open_hours.get(e.id, 0.0),
        )
        for e in db.scalars(scoped_select(Employee, ctx))
    ]


def _unassigned_tasks(db: Session, ctx: RequestContext, project_id: int) -> list[Task]:
    return list(db.scalars(
        scoped_select(Task, ctx)
        .where(Task.project_id == project_id, Task.assignee_id.is_(None), Task.status != "done")
        .order_by(Task.id)
    ))


# ------------------------------------------------------------------- write
def run_allocation(db: Session, ctx: RequestContext, project: Project) -> list[engine.TaskAllocation]:
    if project.org_id != ctx.org_id:  # defence in depth; callers already load via scoped queries
        raise AllocationNotAllowed("Project belongs to another organization")
    if project.status != "active":
        raise AllocationNotAllowed("This project is completed")

    tasks = _unassigned_tasks(db, ctx, project.id)
    task_ids = [t.id for t in tasks]
    if task_ids:  # replace earlier, not-yet-decided proposals for these tasks
        db.execute(delete(AssignmentProposal).where(
            AssignmentProposal.org_id == ctx.org_id,
            AssignmentProposal.task_id.in_(task_ids),
            AssignmentProposal.status == "proposed",
        ))

    needs = [engine.TaskNeed(id=t.id, title=t.title, required_skills=list(t.required_skills),
                             estimated_hours=t.estimated_hours, priority=t.priority) for t in tasks]
    results = engine.allocate(needs, load_candidates(db, ctx))

    for r in results:
        for rank, s in enumerate(r.ranked, start=1):
            db.add(AssignmentProposal(
                org_id=ctx.org_id, task_id=r.task.id, candidate_id=s.candidate.id, rank=rank,
                score=s.score, score_breakdown=s.breakdown, explanation=s.explanation, status="proposed",
            ))

    audit.record(
        db, org_id=ctx.org_id, actor_type="system", action=ALLOCATED_ACTION,
        entity_type="project", entity_id=project.id,
        details={
            "method": engine.METHOD,
            "weights": engine.WEIGHTS,
            "tasks": {
                str(r.task.id): {
                    "eligible": r.eligible_count,
                    "excluded": r.excluded,
                    "top": [[s.candidate.id, s.score] for s in r.ranked],
                }
                for r in results
            },
        },
    )
    db.flush()
    return results


# -------------------------------------------------------------------- read
SIMILAR_LIMIT = 2


class SimilarWork(BaseModel):
    """Accepted work this person did with a skill the task needs. Never shows how it was rated."""

    task_id: int
    title: str
    project_id: int
    project_title: str
    skills: list[str]  # the skills both tasks need


class TaskLesson(BaseModel):
    """What a reviewer wrote after similar work."""

    id: int
    task_title: str
    takeaway: str


class ProposalOut(BaseModel):
    id: int
    rank: int
    candidate_id: int
    candidate_name: str
    score: float
    breakdown: dict
    explanation: str
    status: str
    similar_work: list[SimilarWork] = []


class TaskProposalsOut(BaseModel):
    task_id: int
    title: str
    required_skills: list[str]
    estimated_hours: float
    priority: str
    status: str
    assignee_id: Optional[int]
    eligible_count: Optional[int]
    excluded: dict[str, int]
    needs_manual_assignment: bool  # no eligible candidate was found
    proposals: list[ProposalOut]
    lessons: list[TaskLesson] = []  # for work that isn't finished yet


class ProjectProposalsOut(BaseModel):
    project_id: int
    method: Optional[str]
    weights: Optional[dict[str, float]]
    explanation_source: str
    tasks: list[TaskProposalsOut]


def _candidate_names(db: Session, ctx: RequestContext) -> dict[int, str]:
    return {e.id: e.name for e in db.scalars(scoped_select(Employee, ctx))}


def _shared(a: list[str], b: list[str]) -> list[str]:
    wanted = {s.casefold() for s in b}
    return [s for s in a if s.casefold() in wanted]


def _similar_work(finished: list[tuple[Task, str]], task: Task, employee_id: int) -> list[SimilarWork]:
    """The person's accepted tasks that share a skill: most shared skills first, then newest."""
    found = [(shared, t, project) for t, project in finished if t.assignee_id == employee_id and t.id != task.id
             and (shared := _shared(task.required_skills, t.required_skills))]
    found.sort(key=lambda f: -len(f[0]))  # stable: `finished` is already newest first
    return [SimilarWork(task_id=t.id, title=t.title, project_id=t.project_id, project_title=project, skills=shared)
            for shared, t, project in found[:SIMILAR_LIMIT]]


def _lessons_for(lessons: list[tuple[MemoryItem, Task]], task: Task) -> list[TaskLesson]:
    if task.status == "done":
        return []
    found = [(len(shared), m, t) for m, t in lessons if t.id != task.id
             and (shared := _shared(task.required_skills, t.required_skills))]
    found.sort(key=lambda f: -f[0])
    out = [TaskLesson(id=m.id, task_title=t.title, takeaway=lines[0]) for _, m, t in found if (lines := takeaways(m.content))]
    return out[:SIMILAR_LIMIT]


def get_project_proposals(db: Session, ctx: RequestContext, project_id: int) -> ProjectProposalsOut:
    project = get_scoped_or_404(db, Project, project_id, ctx)
    tasks = list(db.scalars(scoped_select(Task, ctx).where(Task.project_id == project.id).order_by(Task.id)))

    # The latest suggestions of every task: undecided ones for unassigned tasks, and the
    # decided ones (approved / overridden / rejected) that led to each assignment.
    query = scoped_select(AssignmentProposal, ctx).where(AssignmentProposal.task_id.in_([t.id for t in tasks]))
    proposals = db.scalars(query.order_by(AssignmentProposal.task_id, AssignmentProposal.rank)) if tasks else []
    by_task: dict[int, list[AssignmentProposal]] = {}
    for p in proposals:
        by_task.setdefault(p.task_id, []).append(p)

    last_run = db.scalar(
        scoped_select(AuditLog, ctx)
        .where(AuditLog.action == ALLOCATED_ACTION, AuditLog.entity_type == "project", AuditLog.entity_id == project.id)
        .order_by(AuditLog.id.desc())
    )
    run_tasks = last_run.details.get("tasks", {}) if last_run else {}
    names = _candidate_names(db, ctx)
    finished = [(t, title) for t, title in db.execute(
        select(Task, Project.title).join(Project, (Project.id == Task.project_id) & (Project.org_id == Task.org_id))
        .where(Task.org_id == ctx.org_id, Task.status == "done", Task.assignee_id.is_not(None))
        .order_by(Task.completed_at.desc(), Task.id.desc()))]
    lessons = [(m, t) for m, t in db.execute(
        select(MemoryItem, Task).join(Task, (Task.id == MemoryItem.source_id) & (Task.org_id == MemoryItem.org_id))
        .where(MemoryItem.org_id == ctx.org_id, MemoryItem.source_type == "task", MemoryItem.archived.is_(False))
        .order_by(MemoryItem.created_at.desc(), MemoryItem.id.desc()))]

    out = []
    for t in tasks:
        info = run_tasks.get(str(t.id))
        props = by_task.get(t.id, [])
        out.append(TaskProposalsOut(
            task_id=t.id, title=t.title, required_skills=t.required_skills, estimated_hours=t.estimated_hours,
            priority=t.priority, status=t.status, assignee_id=t.assignee_id,
            eligible_count=info["eligible"] if info else None,
            excluded=info["excluded"] if info else {},
            needs_manual_assignment=bool(info) and info["eligible"] == 0,
            proposals=[ProposalOut(
                id=p.id, rank=p.rank, candidate_id=p.candidate_id,
                candidate_name=names.get(p.candidate_id, "Unknown"),
                score=p.score, breakdown=p.score_breakdown, explanation=p.explanation, status=p.status,
                similar_work=_similar_work(finished, t, p.candidate_id),
            ) for p in props],
            lessons=_lessons_for(lessons, t),
        ))
    return ProjectProposalsOut(
        project_id=project.id,
        method=last_run.details.get("method") if last_run else None,
        weights=last_run.details.get("weights") if last_run else None,
        explanation_source=EXPLANATION_SOURCE, tasks=out,
    )
