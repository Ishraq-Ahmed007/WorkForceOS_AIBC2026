from typing import Optional

from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session

from app.deps import RequestContext, get_current_context, get_db
from app.modules.employees import service
from app.modules.employees.schemas import EmployeeProfile, EmployeeSummary

router = APIRouter(prefix="/api/employees", tags=["employees"])


@router.get("", response_model=list[EmployeeSummary])
def list_employees(department_id: Optional[int] = None,
                   ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    return service.list_employees(db, ctx, department_id)


@router.get("/{employee_id}", response_model=EmployeeProfile)
def get_employee(employee_id: int, ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    return service.get_employee_profile(db, ctx, employee_id)
