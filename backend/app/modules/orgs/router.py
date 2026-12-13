from fastapi import APIRouter, Depends
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.scoping import scoped_select
from app.deps import RequestContext, get_current_context, get_db
from app.modules.employees.models import Employee, Skill
from app.modules.orgs.models import Department, Organization

router = APIRouter(prefix="/api", tags=["organization"])


class DepartmentOut(BaseModel):
    id: int
    name: str
    headcount: int


class OrganizationOut(BaseModel):
    id: int
    slug: str | None
    name: str
    industry_package: str
    departments: list[DepartmentOut]
    skills: list[str]  # the workspace's skill names (what tasks may require), A to Z


def _departments(db: Session, ctx: RequestContext) -> list[DepartmentOut]:
    counts = dict(db.execute(
        select(Employee.department_id, func.count()).where(Employee.org_id == ctx.org_id).group_by(Employee.department_id)
    ).all())
    return [DepartmentOut(id=d.id, name=d.name, headcount=counts.get(d.id, 0))
            for d in db.scalars(scoped_select(Department, ctx).order_by(Department.id))]


@router.get("/organization", response_model=OrganizationOut)
def get_organization(ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    org = db.get(Organization, ctx.org_id)  # ctx.org_id was resolved by the backend, never from the client
    skills = sorted(db.scalars(scoped_select(Skill, ctx).with_only_columns(Skill.name)), key=str.lower)
    return OrganizationOut(id=org.id, slug=org.slug, name=org.name, industry_package=org.industry_package,
                           departments=_departments(db, ctx), skills=skills)


@router.get("/departments", response_model=list[DepartmentOut])
def list_departments(ctx: RequestContext = Depends(get_current_context), db: Session = Depends(get_db)):
    return _departments(db, ctx)
