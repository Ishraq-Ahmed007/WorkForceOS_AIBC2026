"""Task workflow and review tests (temporary databases, no network).

Covers: adding tasks, assigning a person (suggested or not), start / submit by
the assignee or a manager on their behalf, reviews (accept, rework), no
self-review, duplicate and stale submissions, roles, workspace isolation,
review privacy, project completion, the task board, rollback and audit logging.
"""
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.modules.audit.models import AuditLog
from app.modules.employees.models import Employee
from app.modules.tasks import workflow
from app.modules.tasks.models import AssignmentProposal, Task, TaskReview
from app.modules.tasks.workflow import ReviewBody, WorkflowConflict
from tests.conftest import (
    EMPLOYEE,
    MANAGER,
    ORBIT,
    SAMPLE_TASKS,
    assign_top_suggestions,
    create_sample_project,
    ctx_of,
    member_of,
)

REQUIREMENTS = "Clarify requirements and acceptance criteria"  # top suggestion: Mei Lin
BACKEND = "Implement backend services"  # given to Aisha Okonkwo (the "employee" sample member) instead
TEST_PLAN = "Write test plan and test cases"
SEEDED_IN_REVIEW = "Regression test v2.1"  # seeded task of Fatima Al-Sayed, already in review


# ------------------------------------------------------------------ helpers
def lookup(session_factory, model, name):
    with session_factory() as db:
        return db.scalar(select(model.id).where(model.name == name))


def count(session_factory, model, *where):
    with session_factory() as db:
        return db.scalar(select(func.count()).select_from(model).where(*where))


def assign(client, task_id, employee_id, headers=MANAGER, reason=None):
    body = {"employee_id": employee_id, **({"reason": reason} if reason else {})}
    return client.post(f"/api/tasks/{task_id}/assign", headers=headers, json=body)


def staffed_project(client, session_factory, choices):
    """A sample project; `choices` maps a task title to an employee name, the rest get their top suggestion."""
    project = create_sample_project(client)
    tasks = {t["title"]: t["id"] for t in project["tasks"]}
    for title, name in choices.items():
        res = assign(client, tasks[title], lookup(session_factory, Employee, name), reason="Test setup")
        assert res.status_code == 200, res.text
    assign_top_suggestions(client, project["id"])
    detail = client.get(f"/api/projects/{project['id']}", headers=MANAGER).json()
    return SimpleNamespace(id=project["id"], tasks=tasks,
                           assignees={t["title"]: t["assignee_name"] for t in detail["tasks"]})


@pytest.fixture
def approved(client, session_factory):
    project = staffed_project(client, session_factory, {BACKEND: "Aisha Okonkwo"})
    assert (project.assignees[BACKEND], project.assignees[REQUIREMENTS]) == ("Aisha Okonkwo", "Mei Lin")
    return project


def start(client, task_id, headers=MANAGER):
    return client.post(f"/api/tasks/{task_id}/start", headers=headers)


def submit(client, task_id, note=None, headers=MANAGER):
    return client.post(f"/api/tasks/{task_id}/submit", headers=headers, json={} if note is None else {"note": note})


def review(client, task_id, rating, outcome, comment=None, headers=MANAGER):
    body = {"rating": rating, "outcome": outcome, **({"comment": comment} if comment is not None else {})}
    return client.post(f"/api/tasks/{task_id}/review", headers=headers, json=body)


def task_view(client, project_id, title, headers=MANAGER):
    detail = client.get(f"/api/projects/{project_id}", headers=headers).json()
    return next(t for t in detail["tasks"] if t["title"] == title)


def to_review(client, task_id):
    """A manager moves a person's task to review on their behalf."""
    assert start(client, task_id).status_code == 200
    assert submit(client, task_id).status_code == 200


def seeded_task(session_factory, title):
    with session_factory() as db:
        return db.scalar(select(Task).where(Task.title == title))


# ------------------------------------------------------------ adding tasks
def test_projects_start_empty_and_take_tasks(client, session_factory):
    res = client.post("/api/projects", headers=MANAGER, json={"title": "  Client   website  ", "deadline": "2027-01-31"})
    assert res.status_code == 201, res.text
    project = res.json()
    assert (project["title"], project["status"], project["tasks"], project["description"]) == (
        "Client website", "active", [], "")
    assert project["deadline"].startswith("2027-01-31")

    added = client.post(f"/api/projects/{project['id']}/tasks", headers=MANAGER, json={
        "title": "Homepage copy", "required_skills": ["technical writing", "Technical Writing"], "estimated_hours": 3})
    assert added.status_code == 201, added.text
    [task] = added.json()["tasks"]
    assert task["required_skills"] == ["Technical Writing"]  # the workspace's spelling, no duplicates
    assert (task["status"], task["assignee_id"], task["priority"]) == ("todo", None, "medium")
    assert task["due_date"].startswith("2027-01-31")  # defaults to the project's deadline
    assert added.json()["unassigned_task_count"] == 1
    assert count(session_factory, AuditLog, AuditLog.action == "task.created", AuditLog.entity_id == task["id"]) == 1


def test_adding_tasks_is_validated(client):
    project = create_sample_project(client, tasks=[], suggest=False)
    url = f"/api/projects/{project['id']}/tasks"
    unknown = client.post(url, headers=MANAGER, json={"title": "Logo", "required_skills": ["Origami"]})
    assert unknown.status_code == 422 and "Origami" in unknown.json()["detail"]
    for bad in ({"title": "x"}, {"title": "Ok title", "estimated_hours": 0}, {"title": "Ok title", "priority": "urgent"},
                {"title": "Ok title", "status": "done"}, {"title": "Ok title", "assignee_id": 1}):
        assert client.post(url, headers=MANAGER, json=bad).status_code == 422, bad
    assert client.post(url, headers=EMPLOYEE, json={"title": "Not allowed"}).status_code == 403
    assert client.post(url, headers=ORBIT, json={"title": "Other workspace"}).status_code == 404
    assert client.get(f"/api/projects/{project['id']}", headers=MANAGER).json()["tasks"] == []


# --------------------------------------------------------------- assigning
def test_assigning_the_top_suggestion_is_recorded_as_recommended(client, session_factory):
    project = create_sample_project(client)
    body = client.get(f"/api/projects/{project['id']}/proposals", headers=MANAGER).json()
    req = next(t for t in body["tasks"] if t["title"] == REQUIREMENTS)
    top, *others = req["proposals"]
    res = assign(client, req["task_id"], top["candidate_id"])
    assert res.status_code == 200 and res.json()["status"] == "todo"

    after = next(t for t in client.get(f"/api/projects/{project['id']}/proposals", headers=MANAGER).json()["tasks"]
                 if t["task_id"] == req["task_id"])
    assert after["assignee_id"] == top["candidate_id"]
    assert [p["status"] for p in after["proposals"]] == ["approved"] + ["rejected"] * len(others)
    with session_factory() as db:
        entry = db.scalar(select(AuditLog).where(AuditLog.action == "task.assigned",
                                                 AuditLog.entity_id == req["task_id"]))
    assert entry.details == {"employee_id": top["candidate_id"], "source": "recommended", "rank": 1}


def test_assigning_someone_else_is_an_override(client, session_factory):
    project = create_sample_project(client)
    task_id = next(t["id"] for t in project["tasks"] if t["title"] == BACKEND)
    aisha = lookup(session_factory, Employee, "Aisha Okonkwo")
    assert assign(client, task_id, aisha, reason="Wants backend experience").status_code == 200
    with session_factory() as db:
        statuses = db.scalars(select(AssignmentProposal.status).where(AssignmentProposal.task_id == task_id)
                              .order_by(AssignmentProposal.rank)).all()
        entry = db.scalar(select(AuditLog).where(AuditLog.action == "task.assigned", AuditLog.entity_id == task_id))
    assert statuses[0] == "overridden" and set(statuses[1:]) <= {"rejected", "approved"}
    assert entry.details["employee_id"] == aisha and entry.details["source"] == "override"
    assert entry.details["reason"] == "Wants backend experience"
    assert task_view(client, project["id"], BACKEND)["assignee_name"] == "Aisha Okonkwo"


def test_assigning_is_checked(client, session_factory):
    project = create_sample_project(client)
    task_id = project["tasks"][0]["id"]
    mei, olivia = lookup(session_factory, Employee, "Mei Lin"), lookup(session_factory, Employee, "Olivia Brown")
    orbit_person = lookup(session_factory, Employee, "Orbit Engineer One")

    assert assign(client, task_id, mei, headers=EMPLOYEE).status_code == 403
    assert assign(client, task_id, mei, headers=ORBIT).status_code == 404
    assert assign(client, task_id, orbit_person).status_code == 422  # not in this workspace
    unavailable = assign(client, task_id, olivia)  # availability 0
    assert unavailable.status_code == 422 and "not available" in unavailable.json()["detail"]
    assert client.post(f"/api/tasks/{task_id}/assign", headers=MANAGER, json={"employee_id": mei, "status": "done"}
                       ).status_code == 422

    assert assign(client, task_id, mei).status_code == 200
    again = assign(client, task_id, olivia)  # a second click, or a stale page
    assert again.status_code in (409, 422)
    assert assign(client, task_id, mei).status_code == 409
    assert count(session_factory, AuditLog, AuditLog.action == "task.assigned") == 1


# ------------------------------------------------------- start and submit
def test_assignee_starts_and_submits_their_own_task(client, session_factory, approved):
    task_id = approved.tasks[BACKEND]
    started = start(client, task_id, headers=EMPLOYEE)
    assert started.status_code == 200 and started.json()["status"] == "in_progress"
    submitted = submit(client, task_id, "Endpoints implemented and unit tested.", headers=EMPLOYEE)
    assert submitted.status_code == 200 and submitted.json()["status"] == "review"

    task = task_view(client, approved.id, BACKEND)
    [note] = task["artifacts"]
    assert (note["kind"], note["title"], note["produced_by_name"]) == ("note", "Completion note", "Aisha Okonkwo")
    assert "produced_by_type" not in note
    assert note["content"] == "Endpoints implemented and unit tested."  # written by the assignee: no "on behalf" line

    with session_factory() as db:
        employee_user = member_of(db, "employee").id
        entries = db.scalars(select(AuditLog).where(AuditLog.entity_type == "task", AuditLog.entity_id == task_id,
                                                    AuditLog.action.in_(["task.started", "task.submitted"]))
                             .order_by(AuditLog.id)).all()
    assert [e.action for e in entries] == ["task.started", "task.submitted"]
    assert all(e.actor_type == "user" and e.actor_id == employee_user for e in entries)
    assert entries[0].details == {} and entries[1].details == {"has_note": True}


def test_employee_cannot_update_someone_elses_task(client, approved):
    task_id = approved.tasks[REQUIREMENTS]  # Mei's task; the employee demo user is Aisha
    assert start(client, task_id, headers=EMPLOYEE).status_code == 403
    assert submit(client, task_id, "not mine", headers=EMPLOYEE).status_code == 403
    assert start(client, task_id, headers={}).status_code == 401
    assert task_view(client, approved.id, REQUIREMENTS)["status"] == "todo"


def test_manager_can_update_on_behalf_and_it_is_recorded(client, session_factory, approved):
    task_id = approved.tasks[REQUIREMENTS]
    assert start(client, task_id).status_code == 200
    assert submit(client, task_id, "User stories agreed with the client.").status_code == 200
    mei = lookup(session_factory, Employee, "Mei Lin")
    with session_factory() as db:
        entries = db.scalars(select(AuditLog).where(AuditLog.entity_id == task_id, AuditLog.entity_type == "task",
                                                    AuditLog.action.in_(["task.started", "task.submitted"]))).all()
    assert all(e.details["on_behalf_of_employee_id"] == mei for e in entries) and len(entries) == 2
    [note] = task_view(client, approved.id, REQUIREMENTS)["artifacts"]
    assert note["produced_by_name"] == "Mei Lin"
    assert note["content"].startswith("Recorded by Elena Petrova on behalf of Mei Lin.")  # honest about who wrote it


def test_steps_must_follow_the_workflow(client, approved):
    task_id = approved.tasks[REQUIREMENTS]
    assert submit(client, task_id).status_code == 409  # not started yet
    assert start(client, task_id).status_code == 200
    assert start(client, task_id).status_code == 409  # double click
    assert submit(client, task_id).status_code == 200
    assert start(client, task_id).status_code == 409 and submit(client, task_id).status_code == 409

    assert start(client, 999999).status_code == 404

    waiting = create_sample_project(client, title="Nobody assigned yet")
    unassigned = start(client, waiting["tasks"][0]["id"])
    assert unassigned.status_code == 409 and "not assigned" in unassigned.json()["detail"]


# ------------------------------------------------------------------ reviews
def test_accepting_work_marks_the_task_done(client, session_factory, approved):
    task_id = approved.tasks[REQUIREMENTS]
    to_review(client, task_id)
    res = review(client, task_id, 4, "accepted", "Clear and complete")
    assert res.status_code == 200, res.text
    assert (res.json()["status"], res.json()["project_status"]) == ("done", "active")
    assert res.json()["completed_at"] is not None

    task = task_view(client, approved.id, REQUIREMENTS)
    [r] = task["reviews"]
    assert (r["outcome"], r["rating"], r["comment"], r["reviewer_name"]) == (
        "accepted", 4, "Clear and complete", "Elena Petrova")
    with session_factory() as db:
        entry = db.scalar(select(AuditLog).where(AuditLog.action == "task.reviewed", AuditLog.entity_id == task_id))
    assert entry.actor_type == "user" and entry.details["outcome"] == "accepted" and entry.details["rating"] == 4


def test_rework_needs_a_comment_and_returns_the_task_to_the_assignee(client, session_factory, approved):
    task_id = approved.tasks[BACKEND]
    start(client, task_id, headers=EMPLOYEE)
    submit(client, task_id, headers=EMPLOYEE)

    assert review(client, task_id, 2, "rework").status_code == 422
    assert review(client, task_id, 2, "rework", "  ").status_code == 422
    assert task_view(client, approved.id, BACKEND)["status"] == "review"
    assert count(session_factory, TaskReview) == 0

    sent_back = review(client, task_id, 2, "rework", "Add pagination to the list endpoints")
    assert sent_back.status_code == 200
    assert (sent_back.json()["status"], sent_back.json()["rework_count"]) == ("in_progress", 1)

    assert submit(client, task_id, "Pagination added.", headers=EMPLOYEE).status_code == 200
    accepted = review(client, task_id, 4, "accepted")
    assert (accepted.json()["status"], accepted.json()["rework_count"]) == ("done", 1)
    task = task_view(client, approved.id, BACKEND)
    assert [r["outcome"] for r in task["reviews"]] == ["accepted", "rework"]  # newest first
    assert task["rework_count"] == 1 and task["completed_at"] is not None


def test_only_managers_review_and_never_their_own_work(client, session_factory, approved):
    task_id = approved.tasks[BACKEND]
    start(client, task_id, headers=EMPLOYEE)
    submit(client, task_id, headers=EMPLOYEE)
    assert review(client, task_id, 5, "accepted", headers=EMPLOYEE).status_code == 403  # even the assignee
    assert review(client, task_id, 5, "accepted", headers={}).status_code == 401

    # A task assigned to the manager herself: she may work on it, but can't review it.
    own = staffed_project(client, session_factory, {REQUIREMENTS: "Elena Petrova"})
    own_task = own.tasks[REQUIREMENTS]
    to_review(client, own_task)
    refused = review(client, own_task, 5, "accepted", "Looks great to me")
    assert refused.status_code == 403 and "your own work" in refused.json()["detail"]
    assert task_view(client, own.id, REQUIREMENTS)["status"] == "review"
    assert count(session_factory, TaskReview) == 0


def test_duplicate_review_is_rejected_and_changes_nothing(client, session_factory, approved):
    task_id = approved.tasks[REQUIREMENTS]
    to_review(client, task_id)
    assert review(client, task_id, 4, "accepted").status_code == 200
    for _ in range(2):  # double click, retry
        assert review(client, task_id, 4, "accepted").status_code == 409
    assert review(client, task_id, 1, "rework", "changed my mind").status_code == 409
    assert count(session_factory, TaskReview) == 1
    assert count(session_factory, AuditLog, AuditLog.action == "task.reviewed") == 1
    assert task_view(client, approved.id, REQUIREMENTS)["rework_count"] == 0


def test_stale_concurrent_review_loses_the_atomic_claim(client, session_factory):
    """Two managers review the same task; the second still sees it 'in review', but only one review counts."""
    task_id = seeded_task(session_factory, SEEDED_IN_REVIEW).id
    with session_factory() as db_a, session_factory() as db_b:
        manager = member_of(db_a, "manager")
        ctx = ctx_of(db_a, "manager")
        stale = db_b.get(Task, task_id)
        db_b.commit()  # end B's read; the loaded object stays in B's session

        workflow.review_task(db_a, ctx, task_id, ReviewBody(rating=5, outcome="accepted"))
        db_a.commit()

        assert stale.status == "review"  # B has not noticed
        with pytest.raises(WorkflowConflict, match="'done' now"):
            workflow.review_task(db_b, ctx, task_id, ReviewBody(rating=1, outcome="rework", comment="late opinion"))
    assert count(session_factory, TaskReview) == 1
    assert seeded_task(session_factory, SEEDED_IN_REVIEW).rework_count == 0


def test_invalid_reviews_change_nothing(client, session_factory, approved):
    task_id = approved.tasks[REQUIREMENTS]
    to_review(client, task_id)
    for bad in ({"rating": 0, "outcome": "accepted"}, {"rating": 6, "outcome": "accepted"},
                {"rating": "great", "outcome": "accepted"}, {"outcome": "accepted"},
                {"rating": 4, "outcome": "maybe"}, {"rating": 4, "outcome": "accepted", "status": "done"},
                {"rating": 4, "outcome": "accepted", "comment": "x" * 2001}):
        assert client.post(f"/api/tasks/{task_id}/review", headers=MANAGER, json=bad).status_code == 422, bad
    assert task_view(client, approved.id, REQUIREMENTS)["status"] == "review"
    assert count(session_factory, TaskReview) == 0
    assert review(client, approved.tasks[BACKEND], 4, "accepted").status_code == 409  # that task isn't in review


def test_failure_during_review_rolls_back(client, session_factory, approved, monkeypatch):
    task_id = approved.tasks[REQUIREMENTS]
    to_review(client, task_id)
    real_record = workflow.audit.record

    def failing_record(db, **kw):
        if kw["action"] == "task.reviewed":
            raise RuntimeError("simulated failure after the task was moved and the review inserted")
        return real_record(db, **kw)

    monkeypatch.setattr(workflow.audit, "record", failing_record)
    with pytest.raises(RuntimeError, match="simulated failure"):
        review(client, task_id, 1, "rework", "This should not be saved")
    monkeypatch.undo()
    task = task_view(client, approved.id, REQUIREMENTS)
    assert (task["status"], task["rework_count"], task["reviews"]) == ("review", 0, [])
    assert review(client, task_id, 4, "accepted").status_code == 200


# ------------------------------------------------------------------ privacy
def test_review_details_are_private_to_managers_and_the_person_reviewed(client, approved):
    start(client, approved.tasks[BACKEND], headers=EMPLOYEE)
    submit(client, approved.tasks[BACKEND], headers=EMPLOYEE)
    review(client, approved.tasks[BACKEND], 5, "accepted", "Clean API")  # Aisha's work
    to_review(client, approved.tasks[REQUIREMENTS])
    review(client, approved.tasks[REQUIREMENTS], 3, "accepted", "Missing edge cases")  # Mei's work

    def first_review(title, headers):
        return task_view(client, approved.id, title, headers)["reviews"][0]

    for title, rating in ((BACKEND, 5), (REQUIREMENTS, 3)):  # managers see everything
        assert first_review(title, MANAGER)["rating"] == rating

    own = first_review(BACKEND, EMPLOYEE)  # Aisha sees the review of her own work
    assert (own["details_visible"], own["rating"], own["comment"]) == (True, 5, "Clean API")
    colleague = first_review(REQUIREMENTS, EMPLOYEE)  # but not the details of a colleague's review
    assert (colleague["details_visible"], colleague["rating"], colleague["comment"]) == (False, None, None)
    assert colleague["outcome"] == "accepted"


# -------------------------------------------------------------- isolation
def test_another_organization_cannot_touch_tasks(client, session_factory, approved):
    task_id = approved.tasks[REQUIREMENTS]
    assert start(client, task_id, headers=ORBIT).status_code == 404
    to_review(client, task_id)
    assert submit(client, task_id, headers=ORBIT).status_code == 404
    assert review(client, task_id, 5, "accepted", headers=ORBIT).status_code == 404
    assert task_view(client, approved.id, REQUIREMENTS)["status"] == "review"
    assert count(session_factory, TaskReview) == 0


# -------------------------------------------------------------- completion
def test_project_completes_when_every_task_is_accepted(client, session_factory, approved):
    detail = client.get(f"/api/projects/{approved.id}", headers=MANAGER).json()
    for t in detail["tasks"]:
        to_review(client, t["id"])
    states = [review(client, t["id"], 4, "accepted").json() for t in detail["tasks"]]
    assert [s["project_status"] for s in states] == ["active"] * 8 + ["completed"]

    done = client.get(f"/api/projects/{approved.id}", headers=MANAGER).json()
    assert (done["status"], done["open_task_count"]) == ("completed", 0)
    assert count(session_factory, AuditLog, AuditLog.action == "project.completed") == 1
    assert client.get("/api/dashboard", headers=MANAGER).json()["kpis"]["active_projects"] == 1  # only the seeded one

    finished_task = detail["tasks"][0]["id"]
    closed = start(client, finished_task)
    assert closed.status_code == 409 and "completed" in closed.json()["detail"]
    new_task = client.post(f"/api/projects/{approved.id}/tasks", headers=MANAGER, json=SAMPLE_TASKS[0])
    assert new_task.status_code == 409 and "completed" in new_task.json()["detail"]
    assert client.post(f"/api/projects/{approved.id}/allocate", headers=MANAGER).status_code == 409


def test_seeded_task_in_review_can_be_accepted(client, session_factory):
    task = seeded_task(session_factory, SEEDED_IN_REVIEW)
    res = review(client, task.id, 5, "accepted", "Thorough regression run")
    assert res.status_code == 200 and (res.json()["status"], res.json()["project_status"]) == ("done", "active")


# -------------------------------------------------------------- task board
def test_task_board_lists_tasks_and_filters_my_tasks(client, approved):
    everything = client.get("/api/tasks", headers=MANAGER).json()
    assert len(everything) == 8 + 9  # seeded project + the new one
    first = everything[0]
    assert first["project_id"] == approved.id  # newest project first
    backend = next(t for t in everything if t["title"] == BACKEND)
    assert (backend["assignee_name"], backend["status"]) == ("Aisha Okonkwo", "todo")
    assert "assignee_type" not in backend

    mine = client.get("/api/tasks", headers=EMPLOYEE, params={"mine": "true"}).json()
    assert [t["title"] for t in mine] == [BACKEND]  # Aisha's only task
    assert client.get("/api/tasks", headers=MANAGER, params={"mine": "true"}).json() == []
    assert len(client.get("/api/tasks", headers=EMPLOYEE).json()) == 17  # employees can see the whole board
    assert client.get("/api/tasks", headers=ORBIT).json() == []  # another organization sees none of it
    assert client.get("/api/tasks").status_code == 401
