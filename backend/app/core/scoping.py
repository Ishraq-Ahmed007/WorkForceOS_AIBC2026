"""Tenant-scoping helpers. Services should load org-owned rows only through these."""
from typing import TypeVar

from fastapi import HTTPException, status
from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.deps import RequestContext

M = TypeVar("M")


def scoped_select(model: type[M], ctx: RequestContext) -> Select:
    """SELECT for `model` limited to the caller's organization."""
    return select(model).where(model.org_id == ctx.org_id)  # type: ignore[attr-defined]


def get_scoped_or_404(db: Session, model: type[M], obj_id: int, ctx: RequestContext) -> M:
    """Fetch one row by id within the caller's org. Rows in other orgs look like 404s."""
    obj = db.scalar(scoped_select(model, ctx).where(model.id == obj_id))  # type: ignore[attr-defined]
    if obj is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, f"{model.__name__} not found")
    return obj
