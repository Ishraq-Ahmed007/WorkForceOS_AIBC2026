from typing import Optional

from pydantic import BaseModel


class SkillLevel(BaseModel):
    name: str
    category: str
    level: int


class EmployeeSummary(BaseModel):
    id: int
    name: str
    title: str
    department_id: Optional[int]
    department: Optional[str]
    availability: float
    availability_label: str  # available | partial | unavailable
    weekly_capacity_hours: int
    assigned_open_hours: float
    workload_ratio: float  # assigned open hours / weekly capacity (can exceed 1.0)
    skills: list[SkillLevel]


class AssignedTask(BaseModel):
    id: int
    title: str
    project_id: int
    status: str
    priority: str
    estimated_hours: float


class EmployeeProfile(EmployeeSummary):
    tasks: list[AssignedTask]
    # Evaluations are only visible to managers and to the employee themself.
    evaluations_visible: bool
    evaluations: Optional[list[dict]] = None
