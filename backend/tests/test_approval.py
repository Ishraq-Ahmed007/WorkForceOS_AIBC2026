"""Manager approval tests (temporary databases, no network).

Covers: tasks stay unassigned until approval, approve/override/reject,
duplicate and stale submissions, roles, organization isolation, rollback
and audit logging.
"""
import pytest
from sqlalchemy import func, select

from app.deps import RequestContext
from app.modules.agents.models import AIAgent
from app.modules.approvals import service as approvals_service
from app.modules.approvals.models import ApprovalRequest
from app.modules.approvals.service import ApprovalConflict, ApproveBody
from app.modules.audit.models import AuditLog
from app.modules.employees.models import Employee
from app.modules.orgs.models import User
from app.modules.projects.models import Project
from app.modules.tasks.models import AssignmentProposal, Task
from tests.conftest import EMPLOYEE, MANAGER, ORBIT

GOAL = "Build a customer feedback portal with login and analytics by Friday."
TEST_PLAN = "Write test plan and test cases"
DOCS = "Write user and API documentation"


# ------------------------------------------------------------------ helpers
def create(client, goal=GOAL):
    res = client.post("/api/projects", headers=MANAGER, json={"goal_text": goal})
    assert res.status_code == 201, res.text
    return res.json()


def proposals(client, pid, headers=MANAGER):
    return client.get(f"/api/projects/{pid}/proposals", headers=headers).json()


def by_title(body):
    return {t["title"]: t for t in body["tasks"]}


def approve(client, pid, approval_id, overrides=(), headers=MANAGER):
    return client.post(f"/api/projects/{pid}/approve", headers=headers,
                       json={"approval_id": approval_id, "overrides": list(overrides)})


def reject(client, pid, approval_id, reason="Team changes next week", headers=MANAGER):
    return client.post(f"/api/projects/{pid}/reject", headers=headers,
                       json={"approval_id": approval_id, "reason": reason})


def snapshot(session_factory, pid):
    """Everything an approval may change, to prove 'nothing changed'."""
    with session_factory() as db:
        return {
            "tasks": [tuple(r) for r in db.execute(
                select(Task.id, Task.assignee_type, Task.assignee_id).where(Task.project_id == pid).order_by(Task.id))],
            "proposals": [tuple(r) for r in db.execute(
                select(AssignmentProposal.id, AssignmentProposal.status).order_by(AssignmentProposal.id))],
            "approvals": [tuple(r) for r in db.execute(
                select(ApprovalRequest.id, ApprovalRequest.status).order_by(ApprovalRequest.id))],
            "stage": db.get(Project, pid).pipeline_stage,
            "audit_rows": db.scalar(select(func.count()).select_from(AuditLog)),
        }


def audit_count(session_factory, action):
    with session_factory() as db:
        return db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == action))


def employee_id(session_factory, name):
    with session_factory() as db:
        return db.scalar(select(Employee.id).where(Employee.name == name))


def agent_id(session_factory, name):
    with session_factory() as db:
        return db.scalar(select(AIAgent.id).where(AIAgent.name == name))


@pytest.fixture
def pending(client):
    """A freshly planned project waiting for approval: (project, proposals body, approval id)."""
    project = create(client)
    body = proposals(client, project["id"])
    return project, body, body["approval"]["id"]


# ---------------------------------------------------- waiting for approval
def test_new_project_waits_for_manager_approval(client, pending):
    project, body, _ = pending
    assert project["pipeline_stage"] == body["pipeline_stage"] == "awaiting_approval"
    assert body["approval"]["status"] == "pending" and body["approval"]["decided_by_name"] is None
    assert all(t["assignee_id"] is None for t in project["tasks"])
    dash = client.get("/api/dashboard", headers=MANAGER).json()
    assert dash["kpis"]["pending_approvals"] == 1
    assert [(a["ref_id"], a["title"]) for a in dash["pending_approvals"]] == [(project["id"], project["title"])]
    employee_dash = client.get("/api/dashboard", headers=EMPLOYEE).json()
    assert employee_dash["kpis"]["pending_approvals"] == 1 and employee_dash["pending_approvals"] == []


# ------------------------------------------------------------------ approve
def test_approve_all_assigns_the_recommended_candidates(client, session_factory, pending):
    project, body, approval_id = pending
    recommended = {t["task_id"]: (t["proposals"][0]["candidate_type"], t["proposals"][0]["candidate_id"])
                   for t in body["tasks"]}
    res = approve(client, project["id"], approval_id)
    assert res.status_code == 200, res.text
    detail = res.json()
    assert detail["pipeline_stage"] == "execute" and detail["unassigned_task_count"] == 0
    assert {t["id"]: (t["assignee_type"], t["assignee_id"]) for t in detail["tasks"]} == recommended
    assert all(t["assignee_name"] for t in detail["tasks"])

    after = proposals(client, project["id"])
    assert after["approval"]["status"] == "approved" and after["approval"]["decided_by_name"] == "Elena Petrova"
    for t in after["tasks"]:
        assert [p["status"] for p in t["proposals"]] == ["approved"] + ["rejected"] * (len(t["proposals"]) - 1)

    assert audit_count(session_factory, "task.assigned") == 9
    assert audit_count(session_factory, "approval.approved") == 1
    dash = client.get("/api/dashboard", headers=MANAGER).json()
    assert dash["kpis"]["pending_approvals"] == 0 and dash["pending_approvals"] == []
    tomas = client.get(f"/api/employees/{employee_id(session_factory, 'Tomás García')}", headers=MANAGER).json()
    assert tomas["assigned_open_hours"] == 10 and tomas["workload_ratio"] == 0.25  # workload now reflects the work


def test_overrides_to_an_alternative_and_to_someone_outside_the_top_three(client, session_factory, pending):
    project, body, approval_id = pending
    tasks = by_title(body)
    qa_agent = agent_id(session_factory, "QA Planner Agent")  # alternative #2 for the test plan
    sofia = employee_id(session_factory, "Sofia Rossi")  # not among the documentation proposals
    res = approve(client, project["id"], approval_id, overrides=[
        {"task_id": tasks[TEST_PLAN]["task_id"], "candidate_type": "agent", "candidate_id": qa_agent,
         "reason": "Ben is needed for the regression cycle"},
        {"task_id": tasks[DOCS]["task_id"], "candidate_type": "human", "candidate_id": sofia,
         "reason": "Sofia wrote the previous user guide"},
    ])
    assert res.status_code == 200, res.text
    assigned = {t["title"]: (t["assignee_type"], t["assignee_name"]) for t in res.json()["tasks"]}
    assert assigned[TEST_PLAN] == ("agent", "QA Planner Agent")
    assert assigned[DOCS] == ("human", "Sofia Rossi")
    assert assigned["Implement user authentication"] == ("human", "Tomás García")  # untouched recommendation

    after = by_title(proposals(client, project["id"]))
    assert [(p["candidate_name"], p["status"]) for p in after[TEST_PLAN]["proposals"]] == [
        ("Ben Oduya", "overridden"), ("QA Planner Agent", "approved"), ("Fatima Al-Sayed", "rejected")]
    assert [p["status"] for p in after[DOCS]["proposals"]] == ["overridden", "rejected", "rejected"]

    with session_factory() as db:
        entry = db.scalar(select(AuditLog).where(AuditLog.action == "task.assigned",
                                                 AuditLog.entity_id == tasks[DOCS]["task_id"]))
        summary = db.scalar(select(AuditLog).where(AuditLog.action == "approval.approved"))
    assert entry.details["source"] == "override" and entry.details["reason"] == "Sofia wrote the previous user guide"
    assert entry.details["recommended"][0] == "agent" and entry.actor_type == "user"
    assert summary.details["overrides"] == 2 and summary.details["assigned"] == 9


# ------------------------------------------------------- roles and isolation
def test_only_managers_can_decide(client, session_factory, pending):
    project, _, approval_id = pending
    before = snapshot(session_factory, project["id"])
    assert approve(client, project["id"], approval_id, headers=EMPLOYEE).status_code == 403
    assert reject(client, project["id"], approval_id, headers=EMPLOYEE).status_code == 403
    assert approve(client, project["id"], approval_id, headers={}).status_code == 401
    assert snapshot(session_factory, project["id"]) == before


def test_another_organization_cannot_decide(client, session_factory, pending):
    project, _, approval_id = pending
    before = snapshot(session_factory, project["id"])
    assert approve(client, project["id"], approval_id, headers=ORBIT).status_code == 404
    assert reject(client, project["id"], approval_id, headers=ORBIT).status_code == 404
    assert snapshot(session_factory, project["id"]) == before


def test_override_to_another_organizations_member_is_rejected_and_rolled_back(client, session_factory, pending):
    project, body, approval_id = pending
    task_id = by_title(body)[DOCS]["task_id"]
    orbit_person = employee_id(session_factory, "Orbit Engineer One")
    orbit_agent = agent_id(session_factory, "Orbit Ledger Agent")
    before = snapshot(session_factory, project["id"])
    for ctype, cid in (("human", orbit_person), ("agent", orbit_agent), ("human", 999999)):
        res = approve(client, project["id"], approval_id, overrides=[
            {"task_id": task_id, "candidate_type": ctype, "candidate_id": cid, "reason": "trying another org"}])
        assert res.status_code == 422 and "not an active member of your organization" in res.json()["detail"]
        assert snapshot(session_factory, project["id"]) == before  # the claim was rolled back too
    assert approve(client, project["id"], approval_id).status_code == 200  # still approvable afterwards


def test_override_to_a_paused_agent_is_rejected(client, session_factory, pending):
    project, body, approval_id = pending
    docs_agent = agent_id(session_factory, "DocsWriter Agent")
    with session_factory() as db:
        db.get(AIAgent, docs_agent).status = "paused"
        db.commit()
    res = approve(client, project["id"], approval_id, overrides=[
        {"task_id": by_title(body)[TEST_PLAN]["task_id"], "candidate_type": "agent", "candidate_id": docs_agent,
         "reason": "testing a paused agent"}])
    assert res.status_code == 422


# -------------------------------------------- duplicate / stale submissions
def test_duplicate_submission_is_rejected_and_changes_nothing(client, session_factory, pending):
    project, _, approval_id = pending
    assert approve(client, project["id"], approval_id).status_code == 200
    after_first = snapshot(session_factory, project["id"])
    for _ in range(3):  # double-click, retry, refresh...
        second = approve(client, project["id"], approval_id)
        assert second.status_code == 409
    assert reject(client, project["id"], approval_id).status_code == 409
    assert snapshot(session_factory, project["id"]) == after_first
    assert audit_count(session_factory, "approval.approved") == 1
    assert audit_count(session_factory, "task.assigned") == 9


def test_stale_concurrent_request_loses_the_atomic_claim(client, session_factory, pending):
    """Two managers open the page; B's view is outdated by the time B submits.

    Even with B's outdated project state, the conditional UPDATE
    (`WHERE status = 'pending'`) lets only one decision through.
    """
    project, _, approval_id = pending
    pid = project["id"]
    with session_factory() as db_a, session_factory() as db_b:
        manager = db_a.scalar(select(User).where(User.demo_key == "manager"))
        ctx = RequestContext(org_id=manager.org_id, user_id=manager.id, role="manager", employee_id=manager.employee_id)
        stale_project = db_b.get(Project, pid)  # B loads the project while it still awaits approval
        db_b.commit()  # end B's read; the loaded object stays in B's session

        approvals_service.approve(db_a, ctx, pid, ApproveBody(approval_id=approval_id))
        db_a.commit()

        assert stale_project.pipeline_stage == "awaiting_approval"  # B has not noticed
        with pytest.raises(ApprovalConflict, match="already approved"):
            approvals_service.approve(db_b, ctx, pid, ApproveBody(approval_id=approval_id))
        db_b.rollback()
    assert audit_count(session_factory, "approval.approved") == 1
    assert audit_count(session_factory, "task.assigned") == 9


def test_rerunning_recommendations_supersedes_the_pending_approval(client, session_factory, pending):
    project, _, old_id = pending
    rerun = client.post(f"/api/projects/{project['id']}/allocate", headers=MANAGER)
    assert rerun.status_code == 200
    new_id = rerun.json()["approval"]["id"]
    assert new_id != old_id and rerun.json()["approval"]["status"] == "pending"
    assert snapshot(session_factory, project["id"])["approvals"] == [(old_id, "superseded"), (new_id, "pending")]

    stale = approve(client, project["id"], old_id)  # approving the outdated view
    assert stale.status_code == 409 and "superseded" in stale.json()["detail"]
    assert all(t[2] is None for t in snapshot(session_factory, project["id"])["tasks"])
    assert approve(client, project["id"], new_id).status_code == 200


def test_approval_id_of_another_project_is_refused(client, session_factory, pending):
    project_a, _, approval_a = pending
    project_b = create(client, "Launch a partner API service with reporting.")
    approval_b = proposals(client, project_b["id"])["approval"]["id"]
    before = (snapshot(session_factory, project_a["id"]), snapshot(session_factory, project_b["id"]))
    assert approve(client, project_a["id"], approval_b).status_code == 422
    assert approve(client, project_a["id"], 999999).status_code == 422
    assert (snapshot(session_factory, project_a["id"]), snapshot(session_factory, project_b["id"])) == before
    assert approve(client, project_a["id"], approval_a).status_code == 200


def test_no_decisions_once_execution_started(client, pending):
    project, _, approval_id = pending
    assert approve(client, project["id"], approval_id).status_code == 200
    assert client.post(f"/api/projects/{project['id']}/allocate", headers=MANAGER).status_code == 409
    assert reject(client, project["id"], approval_id).status_code == 409


# ------------------------------------------------------------------- reject
def test_reject_assigns_nothing_and_allows_new_recommendations(client, session_factory, pending):
    project, _, approval_id = pending
    pid = project["id"]
    assert client.post(f"/api/projects/{pid}/reject", headers=MANAGER, json={"approval_id": approval_id}).status_code == 422
    res = reject(client, pid, approval_id, reason="Team changes next week")
    assert res.status_code == 200 and res.json()["pipeline_stage"] == "allocate"
    assert res.json()["unassigned_task_count"] == 9

    body = proposals(client, pid)
    assert (body["approval"]["status"], body["approval"]["reason"]) == ("rejected", "Team changes next week")
    assert {p["status"] for t in body["tasks"] for p in t["proposals"]} == {"rejected"}
    assert approve(client, pid, approval_id).status_code == 409  # a rejected batch can't be approved later

    rerun = client.post(f"/api/projects/{pid}/allocate", headers=MANAGER).json()
    assert rerun["pipeline_stage"] == "awaiting_approval" and rerun["approval"]["status"] == "pending"
    for t in rerun["tasks"]:  # only the new recommendations are shown, no leftovers from the rejected batch
        assert [p["rank"] for p in t["proposals"]] == list(range(1, len(t["proposals"]) + 1))
        assert {p["status"] for p in t["proposals"]} == {"proposed"}
    assert approve(client, pid, rerun["approval"]["id"]).status_code == 200
    assert audit_count(session_factory, "approval.rejected") == 1


# ----------------------------------------------------------------- failures
def test_failure_midway_rolls_back_the_whole_approval(client, session_factory, pending, monkeypatch):
    project, _, approval_id = pending
    before = snapshot(session_factory, project["id"])
    real_record = approvals_service.audit.record

    def failing_record(db, **kw):
        if kw["action"] == "approval.approved":
            raise RuntimeError("simulated failure after every task was assigned")
        return real_record(db, **kw)

    monkeypatch.setattr(approvals_service.audit, "record", failing_record)
    with pytest.raises(RuntimeError, match="simulated failure"):
        approve(client, project["id"], approval_id)
    monkeypatch.undo()
    assert snapshot(session_factory, project["id"]) == before  # still pending, nothing assigned, no audit rows
    assert approve(client, project["id"], approval_id).status_code == 200


def test_invalid_requests_change_nothing(client, session_factory, pending):
    project, body, approval_id = pending
    pid = project["id"]
    task_id = by_title(body)[DOCS]["task_id"]
    sofia = employee_id(session_factory, "Sofia Rossi")
    with session_factory() as db:
        seeded_task = db.scalar(select(Task.id).where(Task.title == "Fix payment API timeout"))
    override = {"task_id": task_id, "candidate_type": "human", "candidate_id": sofia, "reason": "valid reason"}
    before = snapshot(session_factory, pid)
    bad_bodies = [
        {},  # approval_id missing
        {"approval_id": approval_id, "org_id": 2},  # unknown field
        {"approval_id": approval_id, "overrides": [{**override, "reason": ""}]},  # override needs a reason
        {"approval_id": approval_id, "overrides": [{k: v for k, v in override.items() if k != "reason"}]},
        {"approval_id": approval_id, "overrides": [{**override, "candidate_type": "robot"}]},
        {"approval_id": approval_id, "overrides": [override, override]},  # same task twice
        {"approval_id": approval_id, "overrides": [{**override, "task_id": seeded_task}]},  # task of another project
    ]
    for bad in bad_bodies:
        res = client.post(f"/api/projects/{pid}/approve", headers=MANAGER, json=bad)
        assert res.status_code == 422, (bad, res.text)
        assert snapshot(session_factory, pid) == before


def test_task_without_candidates_needs_a_manual_choice(client, session_factory, pending):
    project, _, _ = pending
    pid = project["id"]
    with session_factory() as db:
        org_id = db.get(Project, pid).org_id
        db.add(Task(org_id=org_id, project_id=pid, title="Quantum research spike",
                    required_skills=["Quantum Computing"], estimated_hours=4))
        db.commit()
    rerun = client.post(f"/api/projects/{pid}/allocate", headers=MANAGER).json()
    orphan = by_title(rerun)["Quantum research spike"]
    assert orphan["needs_manual_assignment"] is True and orphan["proposals"] == []
    approval_id = rerun["approval"]["id"]

    before = snapshot(session_factory, pid)
    res = approve(client, pid, approval_id)
    assert res.status_code == 422 and "Quantum research spike" in res.json()["detail"]
    assert snapshot(session_factory, pid) == before

    hana = employee_id(session_factory, "Hana Kobayashi")
    res = approve(client, pid, approval_id, overrides=[
        {"task_id": orphan["task_id"], "candidate_type": "human", "candidate_id": hana, "reason": "Closest background"}])
    assert res.status_code == 200 and res.json()["unassigned_task_count"] == 0


# -------------------------------------------------------------------- audit
def test_full_decision_trail_is_audited(client, session_factory, pending):
    project, _, approval_id = pending
    approve(client, project["id"], approval_id)
    with session_factory() as db:
        manager_id = db.scalar(select(User.id).where(User.demo_key == "manager"))
        project_trail = db.scalars(select(AuditLog).where(
            AuditLog.entity_type == "project", AuditLog.entity_id == project["id"]).order_by(AuditLog.id)).all()
        assignments = db.scalars(select(AuditLog).where(AuditLog.action == "task.assigned")).all()
    assert [e.action for e in project_trail] == [
        "project.created", "project.planned", "project.allocated", "approval.requested", "approval.approved"]
    assert project_trail[-1].actor_type == "user" and project_trail[-1].actor_id == manager_id
    assert all(e.actor_id == manager_id and e.org_id == project_trail[0].org_id for e in assignments)
    assert {e.details["source"] for e in assignments} == {"recommended"}
