"""Audit log tests (temporary databases, no network).

Covers: managers-only access, organization isolation, filters and paging,
readable descriptions, read-only behaviour, and that employees never see
private review or administration activity on the dashboard.
"""
from datetime import date, timedelta

from sqlalchemy import func, select

from app.modules.audit.models import AuditLog
from app.modules.audit.visibility import AREAS, area_of, visible_to_employees
from tests.conftest import EMPLOYEE, MANAGER, NOBODY, ORBIT
from tests.test_task_workflow import BACKEND, REQUIREMENTS, review, staffed_project, start, submit, to_review


def audit(client, headers=MANAGER, **params):
    res = client.get("/api/audit", headers=headers, params=params)
    assert res.status_code == 200, res.text
    return res.json()


def busy_project(client, session_factory):
    """A staffed project with an accepted task (and its lesson) and a rework."""
    p = staffed_project(client, session_factory, {BACKEND: "Aisha Okonkwo"})
    to_review(client, p.tasks[REQUIREMENTS])
    review(client, p.tasks[REQUIREMENTS], 4, "accepted", "Clear")
    start(client, p.tasks[BACKEND], headers=EMPLOYEE)
    submit(client, p.tasks[BACKEND], headers=EMPLOYEE)
    review(client, p.tasks[BACKEND], 2, "rework", "Add pagination")
    return p


# ------------------------------------------------------------------ access
def test_only_managers_can_read_the_audit_log(client):
    assert client.get("/api/audit", headers=EMPLOYEE).status_code == 403
    assert client.get("/api/audit").status_code == 401
    assert client.get("/api/audit", headers=NOBODY).status_code == 401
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
    created = by_action["project.created"]
    assert created["description"] == "Elena Petrova created project 'Customer Feedback Portal'"
    assert created["link"] == f"/projects/{p.id}"
    added = [e for e in entries if e["action"] == "task.created" and e["entity_id"] == p.tasks[BACKEND]][0]
    assert added["description"] == f"Elena Petrova added the task '{BACKEND}'"
    assert by_action["project.allocated"]["description"] == (
        "Suggested people for the open tasks of 'Customer Feedback Portal'")
    assigned = [e for e in entries if e["action"] == "task.assigned" and e["entity_id"] == p.tasks[BACKEND]][0]
    assert assigned["description"] == f"Elena Petrova assigned '{BACKEND}' to Aisha Okonkwo (not the top suggestion)"
    recommended = [e for e in entries if e["action"] == "task.assigned" and e["entity_id"] == p.tasks[REQUIREMENTS]][0]
    assert recommended["description"] == f"Elena Petrova assigned '{REQUIREMENTS}' to Mei Lin"
    reviewed = [e for e in entries if e["action"] == "task.reviewed" and e["entity_id"] == p.tasks[REQUIREMENTS]][0]
    assert reviewed["description"] == f"Elena Petrova accepted '{REQUIREMENTS}' (rating 4/5)"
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
    assert {e["actor_type"] for e in audit(client, actor_type="system", limit=200)["entries"]} == {"system"}
    project_entries = audit(client, project_id=p.id, limit=200)["entries"]
    task_ids = set(p.tasks.values())
    assert project_entries and all(
        (e["entity_type"] == "project" and e["entity_id"] == p.id) or (e["entity_type"] == "task" and e["entity_id"] in task_ids)
        for e in project_entries)
    one_task = audit(client, entity_type="task", entity_id=p.tasks[BACKEND], limit=200)["entries"]
    assert [e["action"] for e in reversed(one_task)] == [
        "task.created", "task.assigned", "task.started", "task.submitted", "task.reviewed"]
    assert audit(client, project_id=999999)["total"] == 0
    assert client.get("/api/audit", headers=MANAGER, params={"area": "secrets"}).status_code == 422
    assert client.get("/api/audit", headers=MANAGER, params={"actor_type": "agent"}).status_code == 422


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

    manager_feed = client.get("/api/dashboard", headers=MANAGER).json()["recent_activity"]
    employee_feed = client.get("/api/dashboard", headers=EMPLOYEE).json()["recent_activity"]
    assert any(a["action"].startswith(("task.reviewed", "memory.lesson_archived")) for a in manager_feed)
    for a in employee_feed:
        assert visible_to_employees(a["action"]), a["action"]
        assert "rating" not in a["description"] and "Private" not in a["description"]
    assert all(a["description"] for a in employee_feed) and len(employee_feed) == 10


def test_private_action_rules():
    for action in ("task.reviewed", "memory.lesson_archived", "memory.lesson_restored",
                   "invite.created", "role.updated", "plan.licence_redeemed"):
        assert not visible_to_employees(action), action
    for action in ("project.created", "task.created", "task.assigned", "task.submitted",
                   "memory.lesson_created", "member.joined"):
        assert visible_to_employees(action), action
    assert area_of("task.assigned") == "tasks" and area_of("weird.thing") == "other"
