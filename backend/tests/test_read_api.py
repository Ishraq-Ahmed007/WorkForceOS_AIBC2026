"""Read API tests: roles, organization isolation and response contents.

Uses a temporary, migrated and seeded database (never backend/workforceos.db).
"""
import warnings

import pytest
from sqlalchemy import select

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from fastapi.testclient import TestClient

from app.deps import get_db
from app.main import app
from app.modules.agents.models import AIAgent
from app.modules.employees.models import Employee
from app.modules.orgs.models import Organization
from app.seed import NOVA_SLUG, ORBIT_SLUG, seed_missing_demo_orgs

MANAGER = {"X-Demo-User": "manager"}
EMPLOYEE = {"X-Demo-User": "employee"}
ORBIT = {"X-Demo-User": "orbit-manager"}


@pytest.fixture
def client(session_factory):
    with session_factory() as db:
        seed_missing_demo_orgs(db)

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    yield TestClient(app)
    app.dependency_overrides.clear()


@pytest.fixture
def ids(session_factory):
    """Useful ids from the seeded database."""
    with session_factory() as db:
        nova = db.scalar(select(Organization).where(Organization.slug == NOVA_SLUG))
        orbit = db.scalar(select(Organization).where(Organization.slug == ORBIT_SLUG))
        emp = lambda name: db.scalar(select(Employee.id).where(Employee.name == name))  # noqa: E731
        return {
            "nova": nova.id,
            "orbit": orbit.id,
            "priya": emp("Priya Sharma"),
            "aisha": emp("Aisha Okonkwo"),
            "olivia": emp("Olivia Brown"),
            "orbit_employee": emp("Orbit Engineer One"),
            "orbit_agent": db.scalar(select(AIAgent.id).where(AIAgent.org_id == orbit.id)),
            "nova_agent": db.scalar(select(AIAgent.id).where(AIAgent.org_id == nova.id)),
        }


# -------------------------------------------------------------- access
def test_missing_or_unknown_user_is_rejected(client):
    for path in ("/api/me", "/api/dashboard", "/api/employees", "/api/agents", "/api/organization"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers={"X-Demo-User": "nobody"}).status_code == 401


def test_demo_manager_access(client):
    me = client.get("/api/me", headers=MANAGER).json()
    assert me["user"]["role"] == "manager" and me["user"]["name"] == "Elena Petrova"
    assert me["organization"]["name"] == "Nova Software Inc."
    assert me["demo_ai_mode"] is True


def test_employee_access(client, ids):
    me = client.get("/api/me", headers=EMPLOYEE).json()
    assert me["user"]["role"] == "employee" and me["user"]["employee_id"] == ids["aisha"]
    for path in ("/api/dashboard", "/api/employees", "/api/agents", "/api/organization"):
        assert client.get(path, headers=EMPLOYEE).status_code == 200


def test_employee_sees_own_evaluations_but_not_others(client, ids):
    own = client.get(f"/api/employees/{ids['aisha']}", headers=EMPLOYEE).json()
    other = client.get(f"/api/employees/{ids['priya']}", headers=EMPLOYEE).json()
    as_manager = client.get(f"/api/employees/{ids['priya']}", headers=MANAGER).json()
    assert own["evaluations_visible"] is True and own["evaluations"] == []
    assert other["evaluations_visible"] is False and other["evaluations"] is None
    assert as_manager["evaluations_visible"] is True


def test_employee_does_not_get_pending_approval_list(client):
    assert client.get("/api/dashboard", headers=EMPLOYEE).json()["pending_approvals"] == []


# ----------------------------------------------------------- isolation
def test_lists_contain_only_own_org(client):
    nova_emps = client.get("/api/employees", headers=MANAGER).json()
    orbit_emps = client.get("/api/employees", headers=ORBIT).json()
    assert len(nova_emps) == 15 and not any(e["name"].startswith("Orbit") for e in nova_emps)
    assert {e["name"] for e in orbit_emps} == {"Orbit Engineer One", "Orbit Engineer Two"}
    assert len(client.get("/api/agents", headers=MANAGER).json()) == 4
    assert [a["name"] for a in client.get("/api/agents", headers=ORBIT).json()] == ["Orbit Ledger Agent"]


def test_other_org_records_return_404(client, ids):
    assert client.get(f"/api/employees/{ids['orbit_employee']}", headers=MANAGER).status_code == 404
    assert client.get(f"/api/agents/{ids['orbit_agent']}", headers=MANAGER).status_code == 404
    assert client.get(f"/api/agents/{ids['nova_agent']}", headers=ORBIT).status_code == 404


def test_client_supplied_org_id_is_ignored(client, ids):
    headers = {**MANAGER, "X-Org-Id": str(ids["orbit"])}
    assert client.get("/api/organization", headers=headers).json()["id"] == ids["nova"]
    assert client.get("/api/employees", headers=headers, params={"org_id": ids["orbit"]}).json()[0]["name"] != "Orbit Engineer One"
    assert len(client.get("/api/employees", headers=headers).json()) == 15


def test_dashboard_counts_are_org_scoped(client):
    orbit = client.get("/api/dashboard", headers=ORBIT).json()["kpis"]
    assert orbit["employees"] == 2 and orbit["agents_active"] == 1 and orbit["open_tasks"] == 0


# ------------------------------------------------------------ responses
def test_organization_and_departments(client):
    org = client.get("/api/organization", headers=MANAGER).json()
    assert org["slug"] == NOVA_SLUG and org["industry_package"] == "software_company"
    assert [d["name"] for d in org["departments"]] == ["Engineering", "Quality Assurance", "Product & Design", "DevOps & Platform"]
    assert sum(d["headcount"] for d in org["departments"]) == 15
    assert client.get("/api/departments", headers=MANAGER).json() == org["departments"]


def test_employee_list_and_department_filter(client):
    depts = {d["name"]: d["id"] for d in client.get("/api/departments", headers=MANAGER).json()}
    qa = client.get("/api/employees", headers=MANAGER, params={"department_id": depts["Quality Assurance"]}).json()
    assert {e["name"] for e in qa} == {"Fatima Al-Sayed", "Ben Oduya", "Sofia Rossi"}


def test_employee_profile_workload_and_skills(client, ids):
    priya = client.get(f"/api/employees/{ids['priya']}", headers=MANAGER).json()
    assert priya["department"] == "Engineering"
    assert priya["assigned_open_hours"] == 24 and priya["workload_ratio"] == 0.6
    assert priya["skills"][0]["level"] == 5 and {s["name"] for s in priya["skills"]} >= {"Python", "FastAPI"}
    assert [t["title"] for t in priya["tasks"]] == ["Fix payment API timeout"]
    olivia = client.get(f"/api/employees/{ids['olivia']}", headers=MANAGER).json()
    assert olivia["availability_label"] == "unavailable"
    assert client.get("/api/employees/999999", headers=MANAGER).status_code == 404


def test_agents_list_and_detail(client, ids):
    agents = client.get("/api/agents", headers=MANAGER).json()
    release = next(a for a in agents if a["name"] == "Release Assistant Agent")
    assert "request_deployment" in release["allowed_tools"]
    assert release["stats"]["runs_total"] == 0 and release["stats"]["success_rate"] is None
    detail = client.get(f"/api/agents/{ids['nova_agent']}", headers=MANAGER).json()
    assert detail["recent_runs"] == [] and detail["capabilities"]


def test_dashboard_kpis(client):
    dash = client.get("/api/dashboard", headers=MANAGER).json()
    k = dash["kpis"]
    assert (k["employees"], k["employees_available"], k["agents_active"]) == (15, 14, 4)
    assert (k["active_projects"], k["open_tasks"], k["pending_approvals"]) == (1, 7, 0)
    assert 0 < k["avg_workload"] < 1
    assert len(dash["departments"]) == 4 and dash["demo_ai_mode"] is True
    assert dash["recent_activity"][0]["action"] == "seed.completed"
