"""Task workflow and review tests (temporary databases, no network).

Covers: start / submit by the assignee or a manager on their behalf, manager
reviews (accept, rework), no self-review, duplicate and stale submissions,
roles, organization isolation, review privacy, agent rework, project
completion, the task board, rollback and audit logging.
"""
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.deps import RequestContext
from app.modules.agents.models import AIAgent
from app.modules.audit.models import AuditLog
from app.modules.employees.models import Employee
from app.modules.orgs.models import User
from app.modules.tasks import workflow
from app.modules.tasks.models import Task, TaskReview
from app.modules.tasks.workflow import ReviewBody, WorkflowConflict
from tests.conftest import EMPLOYEE, MANAGER, ORBIT

GOAL = "Launch a partner API service with a reporting dashboard and deploy it to production."
REQUIREMENTS = "Clarify requirements and acceptance criteria"  # recommended: Mei Lin
BACKEND = "Implement backend services"  # overridden to Aisha Okonkwo (the "employee" demo user)
TEST_PLAN = "Write test plan and test cases"  # overridden to the QA Planner Agent
SEEDED_IN_REVIEW = "Regression test v2.1"  # seeded task of Fatima Al-Sayed, already in review


# ------------------------------------------------------------------ helpers
def lookup(session_factory, model, name):
    with session_factory() as db:
        return db.scalar(select(model.id).where(model.name == name))


def count(session_factory, model, *where):
    with session_factory() as db:
        return db.scalar(select(func.count()).select_from(model).where(*where))


def approve_project(client, session_factory, overrides):
    """Create and approve a project. `overrides` maps a task title to (candidate_type, candidate_id)."""
    project = client.post("/api/projects", headers=MANAGER, json={"goal_text": GOAL}).json()
    body = client.get(f"/api/projects/{project['id']}/proposals", headers=MANAGER).json()
    tasks = {t["title"]: t["task_id"] for t in body["tasks"]}
    res = client.post(f"/api/projects/{project['id']}/approve", headers=MANAGER, json={
        "approval_id": body["approval"]["id"],
        "overrides": [{"task_id": tasks[title], "candidate_type": ctype, "candidate_id": cid, "reason": "Test setup"}
                      for title, (ctype, cid) in overrides.items()],
    })
    assert res.status_code == 200, res.text
    return SimpleNamespace(id=project["id"], tasks=tasks,
                           assignees={t["title"]: t["assignee_name"] for t in res.json()["tasks"]})


@pytest.fixture
def approved(client, session_factory):
    project = approve_project(client, session_factory, {
        BACKEND: ("human", lookup(session_factory, Employee, "Aisha Okonkwo")),
        TEST_PLAN: ("agent", lookup(session_factory, AIAgent, "QA Planner Agent")),
    })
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


# ------------------------------------------------------- start and submit
def test_assignee_starts_and_submits_their_own_task(client, session_factory, approved):
    task_id = approved.tasks[BACKEND]
    started = start(client, task_id, headers=EMPLOYEE)
    assert started.status_code == 200 and started.json()["status"] == "in_progress"
    submitted = submit(client, task_id, "Endpoints implemented and unit tested.", headers=EMPLOYEE)
    assert submitted.status_code == 200 and submitted.json()["status"] == "review"

    task = task_view(client, approved.id, BACKEND)
    [note] = task["artifacts"]
    assert (note["kind"], note["title"], note["produced_by_type"], note["produced_by_name"]) == (
        "note", "Completion note", "human", "Aisha Okonkwo")
    assert note["content"] == "Endpoints implemented and unit tested."  # written by the assignee: no "on behalf" line

    with session_factory() as db:
        employee_user = db.scalar(select(User.id).where(User.demo_key == "employee"))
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

    agent_task = start(client, approved.tasks[TEST_PLAN])
    assert agent_task.status_code == 409 and "AI agent" in agent_task.json()["detail"]
    assert start(client, 999999).status_code == 404

    waiting = client.post("/api/projects", headers=MANAGER, json={"goal_text": GOAL}).json()  # not approved yet
    not_approved = start(client, waiting["tasks"][0]["id"])
    assert not_approved.status_code == 409 and "approved" in not_approved.json()["detail"]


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
    own = approve_project(client, session_factory, {
        REQUIREMENTS: ("human", lookup(session_factory, Employee, "Elena Petrova"))})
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
        manager = db_a.scalar(select(User).where(User.demo_key == "manager"))
        ctx = RequestContext(org_id=manager.org_id, user_id=manager.id, role="manager", employee_id=manager.employee_id)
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
    client.post(f"/api/tasks/{approved.tasks[TEST_PLAN]}/run-agent", headers=MANAGER)
    review(client, approved.tasks[TEST_PLAN], 4, "accepted", "Good coverage")  # an AI agent's work

    def first_review(title, headers):
        return task_view(client, approved.id, title, headers)["reviews"][0]

    for title, rating in ((BACKEND, 5), (REQUIREMENTS, 3), (TEST_PLAN, 4)):  # managers see everything
        assert first_review(title, MANAGER)["rating"] == rating

    own = first_review(BACKEND, EMPLOYEE)  # Aisha sees the review of her own work
    assert (own["details_visible"], own["rating"], own["comment"]) == (True, 5, "Clean API")
    colleague = first_review(REQUIREMENTS, EMPLOYEE)  # but not the details of a colleague's review
    assert (colleague["details_visible"], colleague["rating"], colleague["comment"]) == (False, None, None)
    assert colleague["outcome"] == "accepted"
    assert first_review(TEST_PLAN, EMPLOYEE)["rating"] == 4  # reviews of AI agents are open


# ----------------------------------------------------------- agents' work
def test_agent_rework_goes_back_to_todo_and_the_next_run_gets_the_feedback(client, approved):
    task_id = approved.tasks[TEST_PLAN]
    assert client.post(f"/api/tasks/{task_id}/run-agent", headers=MANAGER).json()["status"] == "succeeded"
    sent_back = review(client, task_id, 2, "rework", "Add performance scenarios")
    assert (sent_back.json()["status"], sent_back.json()["rework_count"]) == ("todo", 1)

    again = client.post(f"/api/tasks/{task_id}/run-agent", headers=MANAGER)
    assert again.status_code == 200 and again.json()["status"] == "succeeded"
    task = task_view(client, approved.id, TEST_PLAN)
    assert len(task["artifacts"]) == 2 and len(task["agent_runs"]) == 2 and task["status"] == "review"
    newest = task["artifacts"][0]["content"]
    assert "## Reviewer feedback to address\n- Add performance scenarios" in newest
    assert "Reviewer feedback" not in task["artifacts"][1]["content"]
    assert review(client, task_id, 4, "accepted").json()["status"] == "done"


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
    assert client.post(f"/api/projects/{approved.id}/execute", headers=MANAGER).json()["started"] == 3
    detail = client.get(f"/api/projects/{approved.id}", headers=MANAGER).json()
    for t in detail["tasks"]:
        if t["assignee_type"] == "human":
            to_review(client, t["id"])
    states = [review(client, t["id"], 4, "accepted").json() for t in detail["tasks"]]
    assert [s["project_status"] for s in states] == ["active"] * 8 + ["completed"]

    done = client.get(f"/api/projects/{approved.id}", headers=MANAGER).json()
    assert (done["status"], done["pipeline_stage"], done["open_task_count"]) == ("completed", "done", 0)
    assert count(session_factory, AuditLog, AuditLog.action == "project.completed") == 1
    assert client.get("/api/dashboard", headers=MANAGER).json()["kpis"]["active_projects"] == 1  # only the seeded one

    finished_task = detail["tasks"][0]["id"]
    closed = start(client, finished_task)
    assert closed.status_code == 409 and "completed" in closed.json()["detail"]
    assert client.post(f"/api/projects/{approved.id}/execute", headers=MANAGER).status_code == 409


def test_seeded_task_in_review_can_be_accepted(client, session_factory):
    task = seeded_task(session_factory, SEEDED_IN_REVIEW)
    res = review(client, task.id, 5, "accepted", "Thorough regression run")
    assert res.status_code == 200 and (res.json()["status"], res.json()["project_status"]) == ("done", "active")


# -------------------------------------------------------------- task board
def test_task_board_lists_tasks_and_filters_my_tasks(client, approved):
    everything = client.get("/api/tasks", headers=MANAGER).json()
    assert len(everything) == 8 + 9  # seeded project + the new one
    first = everything[0]
    assert first["project_id"] == approved.id and first["project_stage"] == "execute"  # newest project first
    backend = next(t for t in everything if t["title"] == BACKEND)
    assert (backend["assignee_name"], backend["assignee_type"], backend["status"]) == ("Aisha Okonkwo", "human", "todo")
    plan = next(t for t in everything if t["title"] == TEST_PLAN)
    assert (plan["assignee_name"], plan["assignee_type"]) == ("QA Planner Agent", "agent")

    mine = client.get("/api/tasks", headers=EMPLOYEE, params={"mine": "true"}).json()
    assert [t["title"] for t in mine] == [BACKEND]  # Aisha's only task
    assert client.get("/api/tasks", headers=MANAGER, params={"mine": "true"}).json() == []
    assert len(client.get("/api/tasks", headers=EMPLOYEE).json()) == 17  # employees can see the whole board
    assert client.get("/api/tasks", headers=ORBIT).json() == []  # another organization sees none of it
    assert client.get("/api/tasks").status_code == 401
