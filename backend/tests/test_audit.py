"""Audit log tests (temporary databases, no network).

Covers: managers-only access, organization isolation, filters and paging,
readable descriptions, read-only behaviour, and that employees never see
private evaluation or review activity on the dashboard.
"""
from datetime import date, timedelta

from sqlalchemy import func, select

from app.modules.agents.models import AIAgent
from app.modules.audit.models import AuditLog
from app.modules.audit.visibility import AREAS, area_of, visible_to_employees
from app.modules.employees.models import Employee
from tests.conftest import EMPLOYEE, MANAGER, ORBIT
from tests.test_task_workflow import (
    BACKEND, REQUIREMENTS, TEST_PLAN, approve_project, lookup, review, start, submit, to_review)


def audit(client, headers=MANAGER, **params):
    res = client.get("/api/audit", headers=headers, params=params)
    assert res.status_code == 200, res.text
    return res.json()


def busy_project(client, session_factory):
    """An approved project with an accepted (evaluated) task, a rework, and an agent run."""
    p = approve_project(client, session_factory, {
        BACKEND: ("human", lookup(session_factory, Employee, "Aisha Okonkwo")),
        TEST_PLAN: ("agent", lookup(session_factory, AIAgent, "QA Planner Agent")),
    })
    to_review(client, p.tasks[REQUIREMENTS])
    review(client, p.tasks[REQUIREMENTS], 4, "accepted", "Clear")
    start(client, p.tasks[BACKEND], headers=EMPLOYEE)
    submit(client, p.tasks[BACKEND], headers=EMPLOYEE)
    review(client, p.tasks[BACKEND], 2, "rework", "Add pagination")
    client.post(f"/api/tasks/{p.tasks[TEST_PLAN]}/run-agent", headers=MANAGER)
    return p


# ------------------------------------------------------------------ access
def test_only_managers_can_read_the_audit_log(client):
    assert client.get("/api/audit", headers=EMPLOYEE).status_code == 403
    assert client.get("/api/audit").status_code == 401
    assert client.get("/api/audit", headers={"X-Demo-User": "nobody"}).status_code == 401
    assert audit(client)["total"] >= 1  # at least the seed entry


def test_audit_log_is_read_only(client):
    for method in ("post", "put", "patch", "delete"):
        assert getattr(client, method)("/api/audit", headers=MANAGER).status_code == 405
        assert getattr(client, method)("/api/audit/1", headers=MANAGER).status_code in (404, 405)


def test_organizations_only_see_their_own_entries(client, session_factory):
    busy_project(client, session_factory)
    nova = audit(client)
    orbit = audit(client, headers=ORBIT)
    assert orbit["total"] == 1 and orbit["entries"][0]["action"] == "seed.completed"
    nova_ids = {e["id"] for e in nova["entries"]}
    assert orbit["entries"][0]["id"] not in nova_ids
    with session_factory() as db:
        nova_org = db.scalar(select(AuditLog.org_id).where(AuditLog.id == next(iter(nova_ids))))
        assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.org_id == nova_org)) == nova["total"]


# ----------------------------------------------------------- descriptions
def test_entries_have_readable_descriptions_names_and_links(client, session_factory):
    p = busy_project(client, session_factory)
    entries = audit(client, limit=200)["entries"]
    by_action = {}
    for e in entries:
        by_action.setdefault(e["action"], e)
    approved = by_action["approval.approved"]
    assert approved["description"].startswith("Elena Petrova approved 9 assignments for '")
    assert "2 overridden" in approved["description"] and approved["link"] == f"/projects/{p.id}"
    assigned = [e for e in entries if e["action"] == "task.assigned" and e["entity_id"] == p.tasks[BACKEND]][0]
    assert assigned["description"] == f"Elena Petrova assigned '{BACKEND}' to Aisha Okonkwo (override)"
    reviewed = [e for e in entries if e["action"] == "task.reviewed" and e["entity_id"] == p.tasks[REQUIREMENTS]][0]
    assert reviewed["description"] == f"Elena Petrova accepted '{REQUIREMENTS}' (rating 4/5)"
    assert by_action["agent.run_started"]["actor_name"] == "Elena Petrova"
    assert by_action["agent.run_finished"]["actor_type"] == "agent" and by_action["agent.run_finished"]["actor_name"] == "QA Planner Agent"
    assert by_action["evaluation.generated"]["description"].startswith(f"An evaluation of '{REQUIREMENTS}' was created (")
    assert by_action["memory.lesson_created"]["description"] == f"A lesson was saved from '{REQUIREMENTS}'"
    assert by_action["seed.completed"]["description"] == "Demo data was loaded"
    assert all(e["description"] and e["area"] != "other" for e in entries)
    assert entries == sorted(entries, key=lambda e: -e["id"])  # newest first


# ---------------------------------------------------------------- filters
def test_filters_by_area_actor_project_and_entity(client, session_factory):
    p = busy_project(client, session_factory)
    for area, prefixes in AREAS.items():
        entries = audit(client, area=area, limit=200)["entries"]
        assert all(e["action"].startswith(prefixes) for e in entries), area
    assert {e["actor_type"] for e in audit(client, actor_type="agent", limit=200)["entries"]} == {"agent"}
    project_entries = audit(client, project_id=p.id, limit=200)["entries"]
    task_ids = set(p.tasks.values())
    assert project_entries and all(
        (e["entity_type"] == "project" and e["entity_id"] == p.id) or (e["entity_type"] == "task" and e["entity_id"] in task_ids)
        for e in project_entries)
    one_task = audit(client, entity_type="task", entity_id=p.tasks[BACKEND], limit=200)["entries"]
    assert [e["action"] for e in reversed(one_task)] == [
        "task.assigned", "task.started", "task.submitted", "task.reviewed"]
    assert audit(client, project_id=999999)["total"] == 0
    assert client.get("/api/audit", headers=MANAGER, params={"area": "secrets"}).status_code == 422
    assert client.get("/api/audit", headers=MANAGER, params={"actor_type": "robot"}).status_code == 422


def test_text_search_and_dates(client, session_factory):
    busy_project(client, session_factory)
    hits = audit(client, q="sent back", limit=200)["entries"]
    assert [e["action"] for e in hits] == ["task.reviewed"] and "sent back" in hits[0]["description"]
    assert audit(client, q="nothing like this")["total"] == 0
    today = date.today()
    assert audit(client, created_from=str(today - timedelta(days=1)), created_to=str(today + timedelta(days=1)))["total"] > 1
    assert audit(client, created_from=str(today + timedelta(days=2)))["total"] == 0


def test_paging(client, session_factory):
    busy_project(client, session_factory)
    total = audit(client)["total"]
    first, second = audit(client, limit=5, offset=0), audit(client, limit=5, offset=5)
    assert (first["total"], len(first["entries"]), second["offset"]) == (total, 5, 5)
    assert {e["id"] for e in first["entries"]}.isdisjoint({e["id"] for e in second["entries"]})
    assert first["entries"][-1]["id"] > second["entries"][0]["id"]
    assert client.get("/api/audit", headers=MANAGER, params={"limit": 0}).status_code == 422
    assert client.get("/api/audit", headers=MANAGER, params={"limit": 500}).status_code == 422
    assert client.get("/api/audit", headers=MANAGER, params={"offset": -1}).status_code == 422


# ---------------------------------------------------------------- privacy
def test_employees_never_see_private_activity_on_the_dashboard(client, session_factory):
    busy_project(client, session_factory)
    lesson_id = client.get("/api/memory", headers=MANAGER).json()["results"][0]["id"]
    client.post(f"/api/memory/{lesson_id}/archive", headers=MANAGER, json={"reason": "Private reason here"})
    evaluation_id = client.get("/api/evaluations", headers=MANAGER).json()[0]["id"]
    client.post(f"/api/evaluations/{evaluation_id}/review", headers=MANAGER,
                json={"decision": "adjust", "adjusted_overall": 0.5, "note": "Private evaluation note"})

    manager_feed = client.get("/api/dashboard", headers=MANAGER).json()["recent_activity"]
    employee_feed = client.get("/api/dashboard", headers=EMPLOYEE).json()["recent_activity"]
    assert any(a["action"].startswith(("evaluation.", "memory.lesson_archived")) for a in manager_feed)
    for a in employee_feed:
        assert visible_to_employees(a["action"]), a["action"]
        assert "rating" not in a["description"] and "Private" not in a["description"]
    assert all(not a["action"].startswith("agent.tool_") for a in manager_feed + employee_feed)
    assert all(a["description"] for a in employee_feed) and len(employee_feed) == 10


def test_private_action_rules():
    for action in ("evaluation.generated", "evaluation.adjusted", "task.reviewed",
                   "memory.lesson_archived", "memory.lesson_restored"):
        assert not visible_to_employees(action), action
    for action in ("project.created", "approval.approved", "task.assigned", "task.submitted",
                   "agent.run_finished", "memory.lesson_created"):
        assert visible_to_employees(action), action
    assert area_of("sensitive_tool.approved") == "approvals" and area_of("weird.thing") == "other"
