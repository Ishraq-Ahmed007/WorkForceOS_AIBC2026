"""Organizational memory: lessons from accepted work, organization-scoped search, archive.

Rules:
  * A lesson is created ONLY from a task that is done (accepted by a manager).
  * ONE lesson per task. The service returns the existing lesson if there is one,
    and the database's unique index (uq_memory_items_org_source) is the final
    guard: a concurrent duplicate insert fails and the caller returns the winner.
  * Every query filters by the caller's organization.
  * Lessons contain no ratings, evaluations, private review comments, people's
    names or secrets (see lessons.py and redaction.py).
"""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.scoping import scoped_select
from app.core import permissions as P
from app.deps import RequestContext
from app.modules.audit import service as audit
from app.modules.memory.lessons import DeliveredDoc, LessonInputs, build_lesson, takeaways
from app.modules.memory.models import MemoryItem
from app.modules.memory.search import DEFAULT_SEARCH, MemoryFilters, MemorySearch, SearchHit
from app.modules.projects.models import Project
from app.modules.tasks.models import Task, TaskArtifact, TaskReview

LESSON_KIND = "lesson"
SOURCE_TASK = "task"


class MemoryConflict(RuntimeError):
    """409"""


class MemoryNotFound(LookupError):
    """404"""


class ArchiveBody(BaseModel):
    model_config = ConfigDict(extra="forbid")

    reason: str = Field(min_length=3, max_length=500)


class LessonOut(BaseModel):
    id: int
    kind: str
    title: str
    content: str
    takeaways: list[str]
    task_id: Optional[int]
    task_title: Optional[str]
    project_id: Optional[int]
    project_title: Optional[str]
    skills: list[str]
    archived: bool
    created_at: datetime
    score: int = 0
    matched_terms: list[str] = []


class SearchOut(BaseModel):
    results: list[LessonOut]
    total: int
    query_terms: list[str]
    message: Optional[str]


# ------------------------------------------------------------------ create
def find_lesson(db: Session, org_id: int, task_id: int) -> Optional[MemoryItem]:
    return db.scalar(select(MemoryItem).where(
        MemoryItem.org_id == org_id, MemoryItem.source_type == SOURCE_TASK, MemoryItem.source_id == task_id))


def _inputs(db: Session, task: Task, manager_lesson: str) -> LessonInputs:
    project = db.scalar(select(Project).where(Project.id == task.project_id, Project.org_id == task.org_id))
    docs = db.scalars(select(TaskArtifact).where(TaskArtifact.org_id == task.org_id, TaskArtifact.task_id == task.id)
                      .order_by(TaskArtifact.id)).all()
    feedback = []
    if task.assignee_type == "agent":  # reviews of AI agents are open to the organization; of people, private
        feedback = list(db.scalars(select(TaskReview.comment).where(
            TaskReview.org_id == task.org_id, TaskReview.task_id == task.id, TaskReview.outcome == "rework")
            .order_by(TaskReview.id)))
    from app.modules.tasks.service import artifact_title  # local import: tasks.service imports this package
    return LessonInputs(
        project_title=project.title if project else "", goal_text=project.goal_text if project else "",
        task_title=task.title, required_skills=list(task.required_skills or []),
        assignee_type=task.assignee_type or "human",
        documents=[DeliveredDoc(title=artifact_title(d.kind, d.content), kind=d.kind, content=d.content) for d in docs],
        agent_feedback=[f for f in feedback if f], manager_lesson=manager_lesson or "")


def create_lesson_for_task(db: Session, ctx: RequestContext, task: Task, manager_lesson: str = "") -> MemoryItem:
    """Add (flush, not commit) the lesson of an accepted task, or return the existing one."""
    if task.org_id != ctx.org_id:
        raise MemoryNotFound("Task not found")
    if task.status != "done":
        raise MemoryConflict("Only accepted (done) work can become an organizational lesson")
    existing = find_lesson(db, ctx.org_id, task.id)
    if existing is not None:
        return existing
    built = build_lesson(_inputs(db, task, manager_lesson))
    item = MemoryItem(org_id=ctx.org_id, kind=LESSON_KIND, title=built.title, content=built.content,
                      source_type=SOURCE_TASK, source_id=task.id, project_id=task.project_id, archived=False)
    db.add(item)
    db.flush()  # a concurrent duplicate fails HERE with IntegrityError (unique index)
    audit.record(db, org_id=ctx.org_id, actor_type="system", action="memory.lesson_created",
                 entity_type="task", entity_id=task.id,
                 details={"memory_id": item.id, "project_id": task.project_id, "redactions": built.redactions,
                          "has_manager_lesson": bool((manager_lesson or "").strip())})
    return item


def ensure_lesson(db: Session, ctx: RequestContext, task: Task) -> MemoryItem:
    """Create and COMMIT the lesson of an accepted task, safe under concurrent requests.

    If another request saved the same lesson first, the database's unique index
    rejects this insert (IntegrityError); we roll back and return the saved one.
    """
    try:
        item = create_lesson_for_task(db, ctx, task)
        db.commit()
        return item
    except IntegrityError:
        db.rollback()
        item = find_lesson(db, ctx.org_id, task.id)
        if item is None:
            raise
        return item
    except Exception:
        db.rollback()
        raise


# -------------------------------------------------------------------- read
def _out(hit: SearchHit) -> LessonOut:
    m = hit.item
    return LessonOut(id=m.id, kind=m.kind, title=m.title, content=m.content, takeaways=takeaways(m.content),
                     task_id=m.source_id if m.source_type == SOURCE_TASK else None, task_title=hit.task_title,
                     project_id=m.project_id, project_title=hit.project_title, skills=hit.skills,
                     archived=m.archived, created_at=m.created_at, score=hit.score, matched_terms=hit.matched_terms)


def search(db: Session, ctx: RequestContext, query: Optional[str], filters: MemoryFilters,
           engine: MemorySearch = DEFAULT_SEARCH, limit: int = 50) -> SearchOut:
    if not ctx.can(P.MEMORY_MANAGE):
        filters.include_archived = False  # archived lessons: only for people who manage memory
    result = engine.search(db, ctx.org_id, query, filters, limit)
    return SearchOut(results=[_out(h) for h in result.hits], total=len(result.hits),
                     query_terms=result.terms, message=result.message)


def lesson_by_task(db: Session, ctx: RequestContext, task_ids: list[int]) -> dict[int, MemoryItem]:
    if not task_ids:
        return {}
    return {m.source_id: m for m in db.scalars(scoped_select(MemoryItem, ctx).where(
        MemoryItem.source_type == SOURCE_TASK, MemoryItem.source_id.in_(task_ids)))}


# ----------------------------------------------------------------- archive
def set_archived(db: Session, ctx: RequestContext, memory_id: int, archived: bool, reason: str) -> MemoryItem:
    item = db.scalar(scoped_select(MemoryItem, ctx).where(MemoryItem.id == memory_id))
    if item is None:
        raise MemoryNotFound("Lesson not found")
    changed = db.execute(
        update(MemoryItem)
        .where(MemoryItem.id == memory_id, MemoryItem.org_id == ctx.org_id, MemoryItem.archived.is_(not archived))
        .values(archived=archived).execution_options(synchronize_session=False))
    if changed.rowcount != 1:
        raise MemoryConflict(f"This lesson is already {'archived' if archived else 'active'}")
    db.refresh(item)
    audit.record(db, org_id=ctx.org_id, actor_type="user", actor_id=ctx.user_id,
                 action="memory.lesson_archived" if archived else "memory.lesson_restored",
                 entity_type="memory", entity_id=item.id, details={"reason": reason.strip()})
    db.flush()
    return item
