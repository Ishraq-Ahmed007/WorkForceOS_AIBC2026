"""Workforce planner + projects API tests (temporary databases, no network)."""
from datetime import date

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select

from app.ai.planner import (
    DEMO_LABEL,
    PlannedTask,
    PlanValidationError,
    ProjectPlan,
    derive_title,
    goal_words,
    plan_project,
)
from app.ai.providers.base import LLMProvider
from app.ai.service import AIService, AIStatus, AIUnavailable, resolve_provider
from app.config import Settings
from app.industry.loader import load_industry_package
from app.main import app
from app.modules.audit.models import AuditLog
from app.modules.orgs.models import Organization
from app.modules.projects.models import Project
from app.modules.projects.router import provide_ai_service
from app.modules.tasks.models import Task
from app.seed import NOVA_SLUG
from tests.conftest import EMPLOYEE, MANAGER, ORBIT

PKG = load_industry_package("software_company")
ALL_SKILLS = [s.name for s in PKG.skills]
PORTAL_GOAL = "Build a customer feedback portal with login and analytics by Friday. It should be fast."
PORTAL_TASKS = [
    "Clarify requirements and acceptance criteria",
    "Design REST API and data model",
    "Implement backend services",
    "Implement user authentication",
    "Design user interface",
    "Build frontend screens",
    "Build analytics and reporting",
    "Write test plan and test cases",
    "Write user and API documentation",
]
GENERIC_TASKS = [
    "Clarify requirements and acceptance criteria",
    "Write test plan and test cases",
    "Write user and API documentation",
]


def demo_ai() -> AIService:
    return AIService(*resolve_provider(Settings(_env_file=None)))


def plan(goal: str, skills=ALL_SKILLS, ai=None):
    return plan_project(ai or demo_ai(), goal_text=goal, title=derive_title(goal),
                        org_skills=skills, templates=PKG.task_templates)


class FakeLLM(LLMProvider):
    """Stands in for a real model (no network). Returns a fixed plan."""

    name = "fake"

    def __init__(self, skills: list[str]):
        self.skills = skills

    def generate_json(self, request, schema):
        return {"tasks": [{"title": "Do the thing", "required_skills": self.skills, "estimated_hours": 3}],
                "summary": "fake", "matched_keywords": ["should-be-ignored"]}


LLM_STATUS = AIStatus("fake", "fake", "llm", None)


# ------------------------------------------------------- demo planner rules
def test_portal_goal_selects_expected_templates_in_order():
    result, provenance = plan(PORTAL_GOAL)
    assert [t.title for t in result.tasks] == PORTAL_TASKS
    assert provenance["matched_keywords"] == ["analytics", "login", "portal"]
    assert (provenance["mode"], provenance["method"], provenance["label"]) == ("demo", "keyword_template", DEMO_LABEL)
    assert "not a language model" in provenance["label"]


def test_goal_without_keywords_gets_generic_plan():
    result, provenance = plan("Improve onboarding for new hires")
    assert [t.title for t in result.tasks] == GENERIC_TASKS
    assert provenance["matched_keywords"] == []


def test_matching_is_whole_word_only():
    # "rapid" contains "api", "guide" contains "ui": neither may match.
    result, _ = plan("Rapid prototype guide for partners")
    assert [t.title for t in result.tasks] == GENERIC_TASKS


def test_plural_and_case_insensitive_keywords():
    assert {"api", "apis", "ui"} <= goal_words("New APIs and UI")
    titles = [t.title for t in plan("Ship the mobile APP")[0].tasks]
    assert "Prepare deployment pipeline" in titles and "Build frontend screens" in titles


def test_demo_planner_is_deterministic():
    assert plan(PORTAL_GOAL)[0] == plan(PORTAL_GOAL)[0]


def test_templates_needing_missing_skills_are_skipped():
    skills = [s for s in ALL_SKILLS if s != "Security"]
    titles = [t.title for t in plan(PORTAL_GOAL, skills=skills)[0].tasks]
    assert "Implement user authentication" not in titles and len(titles) == 8


def test_no_fitting_template_raises_clear_error():
    with pytest.raises(AIUnavailable, match="No task templates fit"):
        plan(PORTAL_GOAL, skills=["Python"])


def test_title_derivation():
    assert derive_title(PORTAL_GOAL) == "Build a customer feedback portal with login and analytics by Friday"
    long = derive_title("word " * 40)
    assert len(long) <= 81 and long.endswith("…")


# ---------------------------------------------- validation of AI proposals
def test_plan_schema_rejects_bad_shapes():
    task = {"title": "t", "required_skills": ["Python"], "estimated_hours": 1}
    with pytest.raises(ValidationError):
        ProjectPlan(tasks=[])
    with pytest.raises(ValidationError):
        ProjectPlan(tasks=[{**task, "title": f"t{i}"} for i in range(13)])
    with pytest.raises(ValidationError):
        ProjectPlan(tasks=[task, task])  # duplicate titles
    with pytest.raises(ValidationError):
        PlannedTask(**{**task, "estimated_hours": 0})
    with pytest.raises(ValidationError):
        PlannedTask(**{**task, "priority": "urgent"})


def test_llm_plan_with_unknown_skill_is_rejected():
    with pytest.raises(PlanValidationError, match="Rust"):
        plan(PORTAL_GOAL, ai=AIService(FakeLLM(["Rust"]), LLM_STATUS))


def test_llm_plan_provenance_is_derived_from_provider_not_model_output():
    result, provenance = plan(PORTAL_GOAL, ai=AIService(FakeLLM(["python"]), LLM_STATUS))
    assert result.tasks[0].required_skills == ["Python"]  # normalized to the org's spelling
    assert (provenance["mode"], provenance["method"], provenance["provider"]) == ("llm", "llm", "fake")
    assert provenance["matched_keywords"] == []  # model-supplied value ignored


# ------------------------------------------------------------- projects API
def count(session_factory, model, **where):
    with session_factory() as db:
        q = select(func.count()).select_from(model)
        for k, v in where.items():
            q = q.where(getattr(model, k) == v)
        return db.scalar(q)


def test_manager_creates_project_with_unassigned_tasks(client):
    res = client.post("/api/projects", headers=MANAGER, json={"goal_text": PORTAL_GOAL, "deadline": "2026-12-04"})
    assert res.status_code == 201, res.text
    p = res.json()
    assert p["title"] == "Build a customer feedback portal with login and analytics by Friday"
    assert p["pipeline_stage"] == "awaiting_approval"  # planned + recommended; paused for a manager
    assert [t["title"] for t in p["tasks"]] == PORTAL_TASKS
    assert all(t["assignee_id"] is None and t["assignee_type"] is None and t["status"] == "todo" for t in p["tasks"])
    assert p["unassigned_task_count"] == p["task_count"] == 9
    assert all(t["due_date"].startswith("2026-12-04") for t in p["tasks"])
    assert p["plan"]["mode"] == "demo" and p["plan"]["method"] == "keyword_template"
    assert "not a language model" in p["plan"]["label"]
    assert "keyword/template matching" in p["plan_summary"]


def test_explicit_title_is_used(client):
    res = client.post("/api/projects", headers=MANAGER, json={"goal_text": PORTAL_GOAL, "title": "Feedback Portal"})
    assert res.json()["title"] == "Feedback Portal"


def test_list_and_detail(client):
    created = client.post("/api/projects", headers=MANAGER, json={"goal_text": PORTAL_GOAL}).json()
    listed = client.get("/api/projects", headers=EMPLOYEE).json()  # employees may read
    assert [p["title"] for p in listed][:2] == [created["title"], "Mobile App v2 Maintenance"]
    assert client.get(f"/api/projects/{created['id']}", headers=EMPLOYEE).json()["id"] == created["id"]
    seeded = next(p for p in listed if p["title"] == "Mobile App v2 Maintenance")
    assert client.get(f"/api/projects/{seeded['id']}", headers=MANAGER).json()["plan"] is None


def test_employee_cannot_create_and_nothing_is_saved(client, session_factory):
    before = count(session_factory, Project)
    assert client.post("/api/projects", headers=EMPLOYEE, json={"goal_text": PORTAL_GOAL}).status_code == 403
    assert client.post("/api/projects", json={"goal_text": PORTAL_GOAL}).status_code == 401
    assert count(session_factory, Project) == before


@pytest.mark.parametrize("body", [
    {"goal_text": "too short"},
    {"goal_text": "          padded          "},
    {"goal_text": PORTAL_GOAL, "org_id": 2},  # client may not choose the organization
    {"goal_text": PORTAL_GOAL, "status": "done"},
])
def test_invalid_input_is_rejected_and_nothing_saved(client, session_factory, body):
    before = (count(session_factory, Project), count(session_factory, Task))
    assert client.post("/api/projects", headers=MANAGER, json=body).status_code == 422
    assert (count(session_factory, Project), count(session_factory, Task)) == before


def test_org_without_fitting_skills_gets_clear_422(client, session_factory):
    res = client.post("/api/projects", headers=ORBIT, json={"goal_text": PORTAL_GOAL})
    assert res.status_code == 422 and "No task templates fit" in res.json()["detail"]
    assert count(session_factory, Project, org_id=2) == 0


def test_projects_are_org_isolated(client):
    nova_project = client.post("/api/projects", headers=MANAGER, json={"goal_text": PORTAL_GOAL}).json()
    assert client.get(f"/api/projects/{nova_project['id']}", headers=ORBIT).status_code == 404
    assert client.get("/api/projects", headers=ORBIT).json() == []
    assert client.get("/api/projects/999999", headers=MANAGER).status_code == 404


def test_rejected_llm_plan_saves_nothing(client, session_factory):
    app.dependency_overrides[provide_ai_service] = lambda: AIService(FakeLLM(["Rust"]), LLM_STATUS)
    before = count(session_factory, Project)
    res = client.post("/api/projects", headers=MANAGER, json={"goal_text": PORTAL_GOAL})
    assert res.status_code == 422 and "Rust" in res.json()["detail"]
    assert count(session_factory, Project) == before


def test_failure_during_save_rolls_back_everything(client, session_factory, monkeypatch):
    import app.ai.pipeline as pipeline

    real_record = pipeline.audit.record

    def failing_record(db, **kw):
        if kw["action"] == "project.planned":
            raise RuntimeError("simulated failure after project and tasks were inserted")
        return real_record(db, **kw)

    monkeypatch.setattr(pipeline.audit, "record", failing_record)
    before = (count(session_factory, Project), count(session_factory, Task), count(session_factory, AuditLog))
    with pytest.raises(RuntimeError, match="simulated failure"):
        client.post("/api/projects", headers=MANAGER, json={"goal_text": PORTAL_GOAL})
    assert (count(session_factory, Project), count(session_factory, Task), count(session_factory, AuditLog)) == before


def test_creation_is_audited(client, session_factory):
    project_id = client.post("/api/projects", headers=MANAGER, json={"goal_text": PORTAL_GOAL}).json()["id"]
    with session_factory() as db:
        nova_id = db.scalar(select(Organization.id).where(Organization.slug == NOVA_SLUG))
        entries = db.scalars(select(AuditLog).where(AuditLog.entity_type == "project", AuditLog.entity_id == project_id)
                             .order_by(AuditLog.id)).all()
    assert [e.action for e in entries] == ["project.created", "project.planned", "project.allocated", "approval.requested"]
    assert all(e.org_id == nova_id for e in entries)
    assert entries[0].actor_type == "user" and entries[0].actor_id is not None
    assert entries[1].details["provenance"]["provider"] == "demo" and entries[1].details["task_count"] == 9


def test_dashboard_reflects_new_project(client):
    client.post("/api/projects", headers=MANAGER, json={"goal_text": PORTAL_GOAL})
    kpis = client.get("/api/dashboard", headers=MANAGER).json()["kpis"]
    assert kpis["active_projects"] == 2 and kpis["open_tasks"] == 7 + 9
