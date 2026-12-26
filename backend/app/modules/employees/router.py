from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.core import permissions as P
from app.deps import RequestContext, get_current_context, get_db, require_permission
from app.modules.employees import service
from app.modules.employees.schemas import EmployeeProfile, EmployeeSummary, ProfileEdit

router = APIRouter(prefix="/api/employees", tags=["employees"])


@router.get("", response_model=list[EmployeeSummary])
def list_employees(department_id: Optional[int] = None,
                   ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    return service.list_employees(db, ctx, department_id)


@router.get("/{employee_id}", response_model=EmployeeProfile)
def get_employee(employee_id: int, ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    return service.get_employee_profile(db, ctx, employee_id)


@router.patch("/{employee_id}", response_model=EmployeeProfile)
def edit_employee(employee_id: int, body: ProfileEdit,
                  ctx: RequestContext = Depends(require_permission(P.MEMBERS_MANAGE)), db: Session = Depends(get_db)):
    """Change a person's job title, hours, availability and skills."""
    try:
        service.update_profile(db, ctx, employee_id, body)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return service.get_employee_profile(db, ctx, employee_id)
