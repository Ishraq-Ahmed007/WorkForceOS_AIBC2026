from typing import Callable, Literal, Optional

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.scoping import get_scoped_or_404
from app.core import permissions as P
from app.deps import RequestContext, get_current_context, get_db, require_permission
from app.modules.evaluations import service
from app.modules.evaluations.service import (
    DecisionBody, EvaluationConflict, EvaluationForbidden, EvaluationInvalid, EvaluationNotFound, EvaluationOut)
from app.modules.tasks.models import Task

router = APIRouter(prefix="/api", tags=["evaluations"])


def _apply(db: Session, action: Callable[[], EvaluationOut]) -> EvaluationOut:
    try:
        result = action()
        db.commit()
        return result
    except EvaluationNotFound as exc:
        db.rollback()
        raise HTTPException(status.HTTP_404_NOT_FOUND, str(exc)) from exc
    except EvaluationConflict as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, str(exc)) from exc
    except EvaluationForbidden as exc:
        db.rollback()
        raise HTTPException(status.HTTP_403_FORBIDDEN, str(exc)) from exc
    except EvaluationInvalid as exc:
        db.rollback()
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(exc)) from exc
    except Exception:
        db.rollback()
        raise


@router.get("/evaluations", response_model=list[EvaluationOut])
def list_evaluations(review_status: Optional[Literal["pending_review", "accepted", "adjusted", "dismissed"]] = None,
                     ctx: RequestContext = Depends(get_current_context),
                     db: Session = Depends(get_db)):
    """Evaluations the caller may see: managers all; employees their own and those of AI agents."""
    return service.list_evaluations(db, ctx, review_status)


@router.post("/tasks/{task_id}/evaluate", response_model=EvaluationOut)
def evaluate_task(task_id: int, ctx: RequestContext = Depends(require_permission(P.EVALUATIONS_MANAGE)), db: Session = Depends(get_db)):
    """Create the evaluation of a done task that has none yet (returns the existing one otherwise)."""
    def action() -> EvaluationOut:
        task = get_scoped_or_404(db, Task, task_id, ctx)
        return service._outs(db, ctx, [service.generate_for_task(db, ctx, task)])[0]
    return _apply(db, action)


@router.post("/evaluations/{evaluation_id}/review", response_model=EvaluationOut)
def review_evaluation(evaluation_id: int, body: DecisionBody, ctx: RequestContext = Depends(require_permission(P.EVALUATIONS_MANAGE)),
                      db: Session = Depends(get_db)):
    """A manager accepts, adjusts (with a reason) or dismisses (with a reason) an evaluation."""
    return _apply(db, lambda: service.decide(db, ctx, evaluation_id, body))
