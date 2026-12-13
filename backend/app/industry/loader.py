"""Load and validate an industry package YAML file."""
from functools import lru_cache
from pathlib import Path
from typing import Literal

import yaml
from pydantic import BaseModel, Field, model_validator

PACKAGE_DIR = Path(__file__).parent


class SkillDef(BaseModel):
    name: str
    category: str = "general"


class TaskTemplate(BaseModel):
    title: str
    keywords: list[str] = []
    required_skills: list[str]
    estimated_hours: float
    priority: Literal["low", "medium", "high"] = "medium"
    description: str = ""


class EmployeeDef(BaseModel):
    key: str
    name: str
    title: str
    department: str
    availability: float = Field(ge=0, le=1)
    weekly_capacity_hours: int = Field(gt=0)
    skills: dict[str, int]


class AgentDef(BaseModel):
    name: str
    description: str = ""
    capabilities: list[str]
    allowed_tools: list[str]


class UserDef(BaseModel):
    handle: str  # sample login: <handle>@<org slug>.example
    name: str
    owner: bool = False
    roles: list[str] = []  # role names; empty = the default role
    employee: str | None = None


class ExistingTaskDef(BaseModel):
    title: str
    assignee: str
    status: Literal["todo", "in_progress", "review", "done"]
    estimated_hours: float
    required_skills: list[str] = []
    priority: Literal["low", "medium", "high"] = "medium"


class ExistingProjectDef(BaseModel):
    title: str
    goal_text: str
    tasks: list[ExistingTaskDef]


class DemoOrgDef(BaseModel):
    slug: str
    name: str
    employees: list[EmployeeDef]
    agents: list[AgentDef]
    users: list[UserDef]
    existing_projects: list[ExistingProjectDef] = []


class IndustryPackage(BaseModel):
    package: str
    display_name: str
    skills: list[SkillDef]
    departments: list[str]
    task_templates: list[TaskTemplate]
    demo_organization: DemoOrgDef

    @model_validator(mode="after")
    def _check_references(self) -> "IndustryPackage":
        """Catch typos: every referenced skill/department/employee must exist."""
        skills = {s.name for s in self.skills}
        depts = set(self.departments)
        org = self.demo_organization
        emp_keys = {e.key for e in org.employees}
        problems: list[str] = []
        for e in org.employees:
            if e.department not in depts:
                problems.append(f"employee {e.key}: unknown department {e.department!r}")
            problems += [f"employee {e.key}: unknown skill {s!r}" for s in e.skills if s not in skills]
            problems += [f"employee {e.key}: skill level for {s} must be 1-5" for s, lvl in e.skills.items() if not 1 <= lvl <= 5]
        for a in org.agents:
            problems += [f"agent {a.name}: unknown skill {s!r}" for s in a.capabilities if s not in skills]
        for t in self.task_templates:
            problems += [f"template {t.title!r}: unknown skill {s!r}" for s in t.required_skills if s not in skills]
        for u in org.users:
            if u.employee and u.employee not in emp_keys:
                problems.append(f"user {u.handle}: unknown employee {u.employee!r}")
        for p in org.existing_projects:
            for t in p.tasks:
                if t.assignee not in emp_keys:
                    problems.append(f"task {t.title!r}: unknown assignee {t.assignee!r}")
                problems += [f"task {t.title!r}: unknown skill {s!r}" for s in t.required_skills if s not in skills]
        if problems:
            raise ValueError("Industry package errors:\n- " + "\n- ".join(problems))
        return self


@lru_cache
def load_industry_package(name: str = "software_company") -> IndustryPackage:
    path = PACKAGE_DIR / f"{name}.yaml"
    with path.open(encoding="utf-8") as f:
        return IndustryPackage.model_validate(yaml.safe_load(f))
