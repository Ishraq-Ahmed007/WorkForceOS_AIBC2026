from datetime import date, datetime, time
from typing import Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from app.core.scoping import get_scoped_or_404
from app.core import permissions as P
from app.deps import RequestContext, get_current_context, get_db, require_permission
from app.modules.memory import decisions, service
from app.modules.memory.search import MemoryFilters
from app.modules.memory.service import ArchiveBody, LessonOut, MemoryConflict, MemoryNotFound, SearchOut
from app.modules.tasks.models import Task

router = APIRouter(prefix="/api", tags=["memory"])


def _one(db: Session, ctx: RequestContext, memory_id: int) -> LessonOut:
    for lesson in service.search(db, ctx, None, MemoryFilters(include_archived=True), limit=10_000).results:
        if lesson.id == memory_id:
            return lesson
    raise HTTPException(status.HTTP_404_NOT_FOUND, "Lesson not found")


@router.get("/memory", response_model=SearchOut)
def search_memory(
    q: Optional[str] = Query(default=None, max_length=300),
    project_id: Optional[int] = None,
    skill: Optional[str] = Query(default=None, max_length=100),
    kind: Optional[Literal["lesson", "project_summary"]] = None,
    created_from: Optional[date] = None,
    created_to: Optional[date] = None,
    include_archived: bool = False,
    ctx: RequestContext = Depends(get_current_context),
    db: Session = Depends(get_db),
):
    """Search the caller's organization's lessons. Without `q`, lists them newest first."""
    filters = MemoryFilters(
        project_id=project_id, skill=skill, kind=kind,
        created_from=datetime.combine(created_from, time.min) if created_from else None,
        created_to=datetime.combine(created_to, time.max) if created_to else None,
        include_archived=include_archived)
    return service.search(db, ctx, q, filters)


@router.get("/memory/decisions", response_model=decisions.DecisionsOut)
def list_decisions(q: Optional[str] = Query(default=None, max_length=300), project_id: Optional[int] = None,
                   ctx: RequestContext = Depends(require_permission(P.PROMISES_MANAGE)), db: Session = Depends(get_db)):
    """Why each promised date was agreed (or declined), with the saved events behind it. Newest first, or best match for `q`."""
    return decisions.list_decisions(db, ctx, q, project_id)


@router.post("/tasks/{task_id}/lesson", response_model=LessonOut)
def create_lesson(task_id: int, ctx: RequestContext = Depends(require_permission(P.MEMORY_MANAGE)), db: Session = Depends(get_db)):
    """Create the lesson of an accepted task that has none (returns the existing one otherwise)."""
    task = get_scoped_or_404(db, Task, task_id, ctx)
    try:
        item = service.ensure_lesson(db, ctx, task)  # duplicate-safe, see the service
    except MemoryConflict as exc:
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return _one(db, ctx, item.id)


def _archive(db: Session, ctx: RequestContext, memory_id: int, archived: bool, reason: str) -> LessonOut:
    try:
        service.set_archived(db, ctx, memory_id, archived, reason)
        db.commit()
    except MemoryNotFound as exc:
        db.rollback()
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except MemoryConflict as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    return _one(db, ctx, memory_id)


@router.post("/memory/{memory_id}/archive", response_model=LessonOut)
def archive(memory_id: int, body: ArchiveBody, ctx: RequestContext = Depends(require_permission(P.MEMORY_MANAGE)),
            db: Session = Depends(get_db)):
    """Hide a lesson from search (it is kept, and can be restored)."""
    return _archive(db, ctx, memory_id, True, body.reason)


@router.post("/memory/{memory_id}/restore", response_model=LessonOut)
def restore(memory_id: int, body: ArchiveBody, ctx: RequestContext = Depends(require_permission(P.MEMORY_MANAGE)),
            db: Session = Depends(get_db)):
    return _archive(db, ctx, memory_id, False, body.reason)
