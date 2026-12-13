"""Read API tests: roles, organization isolation and response contents.

Uses a temporary, migrated and seeded database (never backend/workforceos.db).
"""
import pytest
from sqlalchemy import select

from app.modules.employees.models import Employee
from app.modules.orgs.models import Organization
from app.seed import NOVA_SLUG, ORBIT_SLUG
from tests.conftest import EMPLOYEE, MANAGER, NOBODY, ORBIT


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
        }


# -------------------------------------------------------------- access
def test_missing_or_unknown_user_is_rejected(client):
    for path in ("/api/me", "/api/dashboard", "/api/employees", "/api/projects", "/api/organization"):
        assert client.get(path).status_code == 401
        assert client.get(path, headers=NOBODY).status_code == 401


def test_demo_manager_access(client):
    me = client.get("/api/me", headers=MANAGER).json()
    assert me["user"]["is_owner"] and me["user"]["name"] == "Elena Petrova"
    assert me["organization"]["name"] == "Nova Software Inc."
    assert me["demo_ai_mode"] is True


def test_employee_access(client, ids):
    me = client.get("/api/me", headers=EMPLOYEE).json()
    assert not me["user"]["is_owner"] and me["user"]["permissions"] == [] and me["user"]["employee_id"] == ids["aisha"]
    for path in ("/api/dashboard", "/api/employees", "/api/projects", "/api/tasks", "/api/organization"):
        assert client.get(path, headers=EMPLOYEE).status_code == 200


def test_profiles_contain_no_evaluations(client, ids):
    profile = client.get(f"/api/employees/{ids['priya']}", headers=MANAGER).json()
    assert not any("evaluation" in key for key in profile)


def test_only_reviewers_get_the_review_queue(client):
    seeded_in_review = "Regression test v2.1"
    manager = client.get("/api/dashboard", headers=MANAGER).json()
    assert [r["title"] for r in manager["review_queue"]] == [seeded_in_review]
    assert manager["review_queue"][0]["assignee_name"] == "Fatima Al-Sayed"
    employee = client.get("/api/dashboard", headers=EMPLOYEE).json()
    assert employee["review_queue"] == [] and employee["kpis"]["in_review"] == 1


# ----------------------------------------------------------- isolation
def test_lists_contain_only_own_org(client):
    nova_emps = client.get("/api/employees", headers=MANAGER).json()
    orbit_emps = client.get("/api/employees", headers=ORBIT).json()
    assert len(nova_emps) == 15 and not any(e["name"].startswith("Orbit") for e in nova_emps)
    assert {e["name"] for e in orbit_emps} == {"Orbit Engineer One", "Orbit Engineer Two"}
    assert len(client.get("/api/projects", headers=MANAGER).json()) == 1
    assert client.get("/api/projects", headers=ORBIT).json() == []


def test_other_org_records_return_404(client, ids):
    assert client.get(f"/api/employees/{ids['orbit_employee']}", headers=MANAGER).status_code == 404
    nova_project = client.get("/api/projects", headers=MANAGER).json()[0]["id"]
    assert client.get(f"/api/projects/{nova_project}", headers=ORBIT).status_code == 404
    assert client.get(f"/api/projects/{nova_project}/proposals", headers=ORBIT).status_code == 404


def test_client_supplied_org_id_is_ignored(client, ids):
    headers = {**MANAGER, "X-Org-Id": str(ids["orbit"])}
    assert client.get("/api/organization", headers=headers).json()["id"] == ids["nova"]
    assert client.get("/api/employees", headers=headers, params={"org_id": ids["orbit"]}).json()[0]["name"] != "Orbit Engineer One"
    assert len(client.get("/api/employees", headers=headers).json()) == 15


def test_dashboard_counts_are_org_scoped(client):
    orbit = client.get("/api/dashboard", headers=ORBIT).json()["kpis"]
    assert orbit["employees"] == 2 and orbit["active_projects"] == 0 and orbit["open_tasks"] == 0


# ------------------------------------------------------------ responses
def test_organization_and_departments(client):
    org = client.get("/api/organization", headers=MANAGER).json()
    assert org["slug"] == NOVA_SLUG and org["industry_package"] == "software_company"
    assert [d["name"] for d in org["departments"]] == ["Engineering", "Quality Assurance", "Product & Design", "DevOps & Platform"]
    assert sum(d["headcount"] for d in org["departments"]) == 15
    assert "Python" in org["skills"] and org["skills"] == sorted(org["skills"], key=str.lower)
    assert client.get("/api/organization", headers=ORBIT).json()["skills"] == ["Python"]  # its own skills only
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


def test_project_list_and_detail(client):
    [summary] = client.get("/api/projects", headers=MANAGER).json()
    assert (summary["title"], summary["status"], summary["task_count"], summary["open_task_count"]) == (
        "Mobile App v2 Maintenance", "active", 8, 7)
    assert summary["unassigned_task_count"] == 0
    detail = client.get(f"/api/projects/{summary['id']}", headers=EMPLOYEE).json()
    assert detail["description"].startswith("Keep the mobile app stable")
    assert len(detail["tasks"]) == 8 and all(t["assignee_name"] for t in detail["tasks"])
    assert client.get("/api/projects/999999", headers=MANAGER).status_code == 404


def test_dashboard_kpis(client):
    dash = client.get("/api/dashboard", headers=MANAGER).json()
    k = dash["kpis"]
    assert (k["employees"], k["employees_available"]) == (15, 14)
    assert (k["active_projects"], k["open_tasks"], k["unassigned_tasks"], k["in_review"]) == (1, 7, 0, 1)
    assert 0 < k["avg_workload"] < 1
    assert len(dash["departments"]) == 4 and dash["demo_ai_mode"] is True
    assert dash["recent_activity"][0]["action"] == "seed.completed"
