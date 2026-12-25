from typing import Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SkillLevel(BaseModel):
    name: str
    category: str
    level: int


class SkillEdit(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(max_length=60)
    level: int = Field(ge=1, le=5)

    @field_validator("name")
    @classmethod
    def _name(cls, v: str) -> str:
        v = " ".join(v.split())
        if len(v) < 2:
            raise ValueError("a skill needs at least 2 characters")
        return v


class ProfileEdit(BaseModel):
    """A person's whole work profile: `skills` replaces the list they had."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=2, max_length=100)
    weekly_capacity_hours: int = Field(ge=1, le=80)
    availability: float = Field(ge=0, le=1)
    skills: list[SkillEdit] = Field(max_length=30)

    @field_validator("skills")
    @classmethod
    def _once_each(cls, v: list[SkillEdit]) -> list[SkillEdit]:
        if len({s.name.casefold() for s in v}) != len(v):
            raise ValueError("each skill can be listed only once")
        return v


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
