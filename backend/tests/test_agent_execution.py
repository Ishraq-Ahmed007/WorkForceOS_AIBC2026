"""AI agent execution tests (temporary databases, no network).

Covers: permission-checked tools, sensitive tools that never execute, saved
artifacts, duplicate starts, roles, organization isolation, rollback on
failure, honest labelling and audit logging.
"""
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from app.ai import agent_runner
from app.ai.agent_work import DEMO_LABEL, DEMO_NOTICE
from app.ai.providers.base import LLMProvider
from app.ai.service import AIService, AIStatus
from app.ai.tools.builtin import REGISTRY
from app.ai.tools.registry import Tool, ToolContext
from app.deps import RequestContext
from app.main import app
from app.modules.agents.models import AgentRun, AIAgent
from app.modules.approvals.models import ApprovalRequest
from app.modules.audit.models import AuditLog
from app.modules.memory.models import MemoryItem
from app.modules.orgs.models import Organization, User
from app.modules.projects.models import Project
from app.modules.projects.router import provide_ai_service
from app.modules.tasks.models import Task, TaskArtifact
from app.seed import ORBIT_SLUG
from tests.conftest import EMPLOYEE, MANAGER, ORBIT

GOAL = "Launch a partner API service with a reporting dashboard and deploy it to production."
TEST_PLAN = "Write test plan and test cases"
DOCS = "Write user and API documentation"
DEPLOY = "Prepare deployment pipeline"
BACKEND = "Implement backend services"
LLM_STATUS = AIStatus("fake", "fake", "llm", None)


class FakeLLM(LLMProvider):
    """Stands in for a real model (no network). Returns a fixed answer."""

    name = "fake"

    def __init__(self, payload: dict):
        self.payload = payload

    def generate_json(self, request, schema):
        return self.payload


# ------------------------------------------------------------------ helpers
def agent_id(session_factory, name):
    with session_factory() as db:
        return db.scalar(select(AIAgent.id).where(AIAgent.name == name))


def count(session_factory, model, *where):
    with session_factory() as db:
        return db.scalar(select(func.count()).select_from(model).where(*where))


@pytest.fixture
def approved(client, session_factory):
    """An approved project with three agent tasks: test plan (QA agent, by override), docs and deployment."""
    project = client.post("/api/projects", headers=MANAGER, json={"goal_text": GOAL}).json()
    body = client.get(f"/api/projects/{project['id']}/proposals", headers=MANAGER).json()
    tasks = {t["title"]: t["task_id"] for t in body["tasks"]}
    res = client.post(f"/api/projects/{project['id']}/approve", headers=MANAGER, json={
        "approval_id": body["approval"]["id"],
        "overrides": [{"task_id": tasks[TEST_PLAN], "candidate_type": "agent",
                       "candidate_id": agent_id(session_factory, "QA Planner Agent"),
                       "reason": "Use the QA agent for the first draft"}],
    })
    assert res.status_code == 200, res.text
    assignees = {t["title"]: t["assignee_name"] for t in res.json()["tasks"]}
    assert (assignees[TEST_PLAN], assignees[DOCS], assignees[DEPLOY]) == (
        "QA Planner Agent", "DocsWriter Agent", "Release Assistant Agent")
    return SimpleNamespace(id=project["id"], tasks=tasks)


def run(client, task_id, headers=MANAGER):
    return client.post(f"/api/tasks/{task_id}/run-agent", headers=headers)


def task_view(client, project_id, title):
    detail = client.get(f"/api/projects/{project_id}", headers=MANAGER).json()
    return next(t for t in detail["tasks"] if t["title"] == title)


def steps_of(run_body):
    return [(s["tool"], s["status"]) for s in run_body["steps"]]


def decide(client, approval_id, decision, reason=None, headers=MANAGER):
    body = {"decision": decision, **({"reason": reason} if reason is not None else {})}
    return client.post(f"/api/approvals/{approval_id}/decide", headers=headers, json=body)


# ------------------------------------------------------------ a normal run
def test_agent_run_saves_a_labelled_artifact_and_moves_the_task_to_review(client, approved):
    res = run(client, approved.tasks[DOCS])
    assert res.status_code == 200, res.text
    body = res.json()
    assert (body["status"], body["error"], body["agent_name"]) == ("succeeded", None, "DocsWriter Agent")
    assert steps_of(body) == [
        ("read_task_context", "ok"), ("search_memory", "ok"), ("generate_work_product", "ok"),
        ("save_task_artifact", "ok"), ("update_task_status", "ok")]
    assert body["generated_by"] == DEMO_LABEL and "not a language model" in body["generated_by"]
    assert body["sensitive_requests"] == []

    task = task_view(client, approved.id, DOCS)
    assert task["status"] == "review"  # a human still has to review it; agents can't mark work done
    [artifact] = task["artifacts"]
    assert (artifact["kind"], artifact["produced_by_type"], artifact["produced_by_name"]) == ("doc", "agent", "DocsWriter Agent")
    assert artifact["title"] == f"Working document: {DOCS}"
    assert artifact["content"].splitlines()[2] == DEMO_NOTICE  # labelled as template output, right under the title
    assert "Launch a partner API service" in artifact["content"]
    assert task["agent_runs"][0]["id"] == body["id"]


def test_qa_agent_produces_a_test_plan(client, approved):
    assert run(client, approved.tasks[TEST_PLAN]).json()["status"] == "succeeded"
    [artifact] = task_view(client, approved.id, TEST_PLAN)["artifacts"]
    assert artifact["kind"] == "test_plan" and artifact["title"] == f"Test plan: {TEST_PLAN}"
    assert f"| {BACKEND} |" in artifact["content"] and "## Exit criteria" in artifact["content"]


# ---------------------------------------------------------- sensitive tools
def test_sensitive_tool_is_not_executed_and_waits_for_a_human(client, session_factory, approved):
    body = run(client, approved.tasks[DEPLOY]).json()
    # The real request_deployment handler raises if it is ever called, which would make the run "failed".
    assert body["status"] == "blocked" and body["error"] is None
    assert ("request_deployment", "approval_required") in steps_of(body)
    [request] = body["sensitive_requests"]
    assert (request["tool"], request["status"], request["args"]["environment"]) == ("request_deployment", "pending", "staging")

    task = task_view(client, approved.id, DEPLOY)
    assert task["status"] == "review"
    assert "Nothing has been deployed" in task["artifacts"][0]["content"]

    dash = client.get("/api/dashboard", headers=MANAGER).json()
    [pending] = dash["pending_approvals"]
    assert pending["kind"] == "sensitive_tool" and pending["project_id"] == approved.id
    assert pending["title"] == f"Release Assistant Agent requests request_deployment: {DEPLOY}"
    assert client.get("/api/dashboard", headers=EMPLOYEE).json()["pending_approvals"] == []

    agents = {a["name"]: a["stats"] for a in client.get("/api/agents", headers=MANAGER).json()}
    release = agents["Release Assistant Agent"]
    assert (release["runs_total"], release["runs_blocked"], release["success_rate"]) == (1, 1, None)


def test_manager_approval_of_a_sensitive_request_is_recorded_once(client, session_factory, approved):
    body = run(client, approved.tasks[DEPLOY]).json()
    approval_id = body["sensitive_requests"][0]["approval_id"]
    res = decide(client, approval_id, "approve")
    assert res.status_code == 200 and res.json()["status"] == "approved"
    assert "does not perform real deployments" in res.json()["note"]

    latest = task_view(client, approved.id, DEPLOY)["agent_runs"][0]
    assert latest["status"] == "succeeded"
    assert latest["steps"][-1]["type"] == "human" and steps_of(latest)[-1] == ("request_deployment", "approved")
    assert latest["sensitive_requests"][0]["decided_by_name"] == "Elena Petrova"

    assert decide(client, approval_id, "approve").status_code == 409  # duplicate
    assert decide(client, approval_id, "reject", "changed my mind").status_code == 409
    assert count(session_factory, AuditLog, AuditLog.action == "sensitive_tool.approved") == 1
    assert client.get("/api/dashboard", headers=MANAGER).json()["kpis"]["pending_approvals"] == 0
    stats = {a["name"]: a["stats"] for a in client.get("/api/agents", headers=MANAGER).json()}["Release Assistant Agent"]
    assert (stats["runs_blocked"], stats["runs_succeeded"], stats["success_rate"]) == (0, 1, 1.0)


def test_rejecting_a_sensitive_request_needs_a_reason(client, approved):
    approval_id = run(client, approved.tasks[DEPLOY]).json()["sensitive_requests"][0]["approval_id"]
    assert decide(client, approval_id, "reject").status_code == 422
    assert decide(client, approval_id, "reject", "  ").status_code == 422
    assert decide(client, approval_id, "maybe").status_code == 422
    assert task_view(client, approved.id, DEPLOY)["agent_runs"][0]["sensitive_requests"][0]["status"] == "pending"

    res = decide(client, approval_id, "reject", "Staging is frozen this week")
    assert res.status_code == 200 and res.json()["status"] == "rejected"
    latest = task_view(client, approved.id, DEPLOY)["agent_runs"][0]
    assert latest["status"] == "succeeded"  # the agent's own work was done; only the request was declined
    assert latest["sensitive_requests"][0]["reason"] == "Staging is frozen this week"
    assert steps_of(latest)[-1] == ("request_deployment", "rejected")


# ------------------------------------------------------- roles and isolation
def test_only_managers_can_run_agents_or_decide(client, session_factory, approved):
    assert run(client, approved.tasks[DOCS], headers=EMPLOYEE).status_code == 403
    assert run(client, approved.tasks[DOCS], headers={}).status_code == 401
    assert client.post(f"/api/projects/{approved.id}/execute", headers=EMPLOYEE).status_code == 403
    assert count(session_factory, AgentRun) == 0
    assert task_view(client, approved.id, DOCS)["status"] == "todo"

    approval_id = run(client, approved.tasks[DEPLOY]).json()["sensitive_requests"][0]["approval_id"]
    assert decide(client, approval_id, "approve", headers=EMPLOYEE).status_code == 403
    assert decide(client, approval_id, "approve", headers={}).status_code == 401
    assert count(session_factory, ApprovalRequest, ApprovalRequest.id == approval_id,
                 ApprovalRequest.status == "pending") == 1


def test_another_organization_cannot_run_or_decide(client, session_factory, approved):
    assert run(client, approved.tasks[DOCS], headers=ORBIT).status_code == 404
    assert client.post(f"/api/projects/{approved.id}/execute", headers=ORBIT).status_code == 404
    approval_id = run(client, approved.tasks[DEPLOY]).json()["sensitive_requests"][0]["approval_id"]
    assert decide(client, approval_id, "approve", headers=ORBIT).status_code == 404
    assert count(session_factory, ApprovalRequest, ApprovalRequest.id == approval_id,
                 ApprovalRequest.status == "pending") == 1
    assert count(session_factory, AgentRun) == 1


def test_runs_are_refused_for_tasks_that_are_not_ready(client, session_factory, approved):
    human_task = run(client, approved.tasks[BACKEND])
    assert human_task.status_code == 409 and "not assigned to an AI agent" in human_task.json()["detail"]
    assert run(client, 999999).status_code == 404

    docs_agent = agent_id(session_factory, "DocsWriter Agent")
    with session_factory() as db:
        db.get(AIAgent, docs_agent).status = "paused"
        db.commit()
    paused = run(client, approved.tasks[DOCS])
    assert paused.status_code == 409 and "paused" in paused.json()["detail"]

    # A project that is still waiting for approval: even a task that names an agent can't start.
    waiting = client.post("/api/projects", headers=MANAGER, json={"goal_text": GOAL}).json()
    with session_factory() as db:
        task = db.scalar(select(Task).where(Task.project_id == waiting["id"], Task.title == TEST_PLAN))
        task.assignee_type, task.assignee_id = "agent", agent_id(session_factory, "QA Planner Agent")
        db.commit()
        waiting_task = task.id
    not_approved = run(client, waiting_task)
    assert not_approved.status_code == 409 and "approved" in not_approved.json()["detail"]
    assert count(session_factory, AgentRun) == 0 and count(session_factory, TaskArtifact) == 0


# --------------------------------------------------------- duplicate starts
def test_a_task_cannot_be_run_twice(client, session_factory, approved):
    assert run(client, approved.tasks[DOCS]).status_code == 200
    for _ in range(2):  # double click, retry
        again = run(client, approved.tasks[DOCS])
        assert again.status_code == 409 and "already started" in again.json()["detail"]
    assert count(session_factory, AgentRun) == 1 and count(session_factory, TaskArtifact) == 1


def test_stale_second_start_loses_the_atomic_claim(client, session_factory, approved):
    """Two managers click "Run": B still sees the task as 'todo', but only one claim can succeed."""
    task_id = approved.tasks[DOCS]
    with session_factory() as db_a, session_factory() as db_b:
        manager = db_a.scalar(select(User).where(User.demo_key == "manager"))
        ctx = RequestContext(org_id=manager.org_id, user_id=manager.id, role="manager", employee_id=manager.employee_id)
        stale_task = db_b.get(Task, task_id)
        db_b.commit()  # end B's read; the loaded object stays in B's session

        agent_runner._start(db_a, ctx, task_id)  # A claims the task
        assert stale_task.status == "todo"  # B has not noticed
        with pytest.raises(agent_runner.AgentRunNotAllowed, match="already started"):
            agent_runner._start(db_b, ctx, task_id)
    assert count(session_factory, AgentRun) == 1


# ------------------------------------------- what the model may and may not do
def test_tools_requested_by_the_model_are_permission_checked(client, session_factory, approved):
    app.dependency_overrides[provide_ai_service] = lambda: AIService(FakeLLM({
        "kind": "doc",
        "content": "# Guide\n\nA document written by the fake model for this test, long enough to be valid.",
        "summary": "fake",
        "requested_actions": [
            {"tool": "request_deployment", "args": {"environment": "production"}},  # not on DocsWriter's allow list
            {"tool": "delete_database", "args": {}},  # no such tool
            {"tool": "update_task_status", "args": {"status": "done"}},  # agents can't mark work done
        ],
    }), LLM_STATUS)
    body = run(client, approved.tasks[DOCS]).json()
    assert body["status"] == "succeeded"
    assert steps_of(body)[4:7] == [
        ("request_deployment", "denied"), ("delete_database", "denied"), ("update_task_status", "error")]
    assert "not permitted" in body["steps"][4]["detail"] and body["steps"][5]["detail"] == "Unknown tool"
    assert body["generated_by"] == "Written by the fake language model"  # derived from the provider, not from model output
    assert count(session_factory, ApprovalRequest, ApprovalRequest.kind == "sensitive_tool") == 0
    task = task_view(client, approved.id, DOCS)
    assert task["status"] == "review" and task["artifacts"][0]["title"] == "Guide"
    assert count(session_factory, AuditLog, AuditLog.action == "agent.tool_denied") == 2


def test_invalid_model_output_falls_back_to_the_demo_template(client, approved):
    app.dependency_overrides[provide_ai_service] = lambda: AIService(FakeLLM({"nonsense": True}), LLM_STATUS)
    body = run(client, approved.tasks[DOCS]).json()
    assert body["status"] == "succeeded" and body["generated_by"] == DEMO_LABEL
    ai_step = next(s for s in body["steps"] if s["type"] == "ai")
    assert "fake failed 2 times" in ai_step["output"]["fallback_reason"]


# ------------------------------------------------------------------ failure
def test_failed_run_is_recorded_rolled_back_and_can_be_retried(client, session_factory, approved, monkeypatch):
    def explode(tc, args):
        raise RuntimeError("simulated crash after the artifact was saved")

    monkeypatch.setitem(REGISTRY._tools, "update_task_status", Tool("update_task_status", "broken for this test", explode))
    res = run(client, approved.tasks[DEPLOY])
    assert res.status_code == 200
    failed = res.json()
    assert failed["status"] == "failed" and "simulated crash" in failed["error"]
    assert all(s["undone"] for s in failed["steps"]) and ("save_task_artifact", "ok") in steps_of(failed)
    task = task_view(client, approved.id, DEPLOY)
    assert task["status"] == "todo" and task["artifacts"] == []  # the saved artifact was rolled back
    assert count(session_factory, ApprovalRequest, ApprovalRequest.kind == "sensitive_tool") == 0  # and its request
    assert count(session_factory, AuditLog, AuditLog.action == "agent.run_failed") == 1

    monkeypatch.undo()
    assert run(client, approved.tasks[DEPLOY]).json()["status"] == "blocked"  # works again
    stats = {a["name"]: a["stats"] for a in client.get("/api/agents", headers=MANAGER).json()}["Release Assistant Agent"]
    assert (stats["runs_total"], stats["runs_failed"], stats["runs_blocked"]) == (2, 1, 1)


# ------------------------------------------------------------- run them all
def test_execute_runs_every_ready_agent_task_once(client, session_factory, approved):
    res = client.post(f"/api/projects/{approved.id}/execute", headers=MANAGER)
    assert res.status_code == 200 and res.json()["started"] == 3
    assert sorted(r["status"] for r in res.json()["runs"]) == ["blocked", "succeeded", "succeeded"]
    detail = client.get(f"/api/projects/{approved.id}", headers=MANAGER).json()
    by_title = {t["title"]: t for t in detail["tasks"]}
    assert {by_title[t]["status"] for t in (TEST_PLAN, DOCS, DEPLOY)} == {"review"}
    assert by_title[BACKEND]["status"] == "todo" and by_title[BACKEND]["agent_runs"] == []  # human tasks untouched
    assert client.post(f"/api/projects/{approved.id}/execute", headers=MANAGER).json()["started"] == 0
    assert count(session_factory, AgentRun) == 3

    waiting = client.post("/api/projects", headers=MANAGER, json={"goal_text": GOAL}).json()
    assert client.post(f"/api/projects/{waiting['id']}/execute", headers=MANAGER).status_code == 409


# -------------------------------------------------------------------- audit
def test_agent_actions_are_audited(client, session_factory, approved):
    run_id = run(client, approved.tasks[DOCS]).json()["id"]
    docs_agent = agent_id(session_factory, "DocsWriter Agent")
    with session_factory() as db:
        entries = db.scalars(select(AuditLog).where(
            AuditLog.entity_type == "task", AuditLog.entity_id == approved.tasks[DOCS],
            AuditLog.action.like("agent.%")).order_by(AuditLog.id)).all()
        org_id = db.get(Project, approved.id).org_id
    assert [e.action for e in entries] == [
        "agent.run_started", "agent.tool_ok", "agent.tool_ok", "agent.tool_ok", "agent.tool_ok", "agent.run_finished"]
    assert entries[0].actor_type == "user"  # a manager started it
    assert all(e.actor_type == "agent" and e.actor_id == docs_agent for e in entries[1:])
    assert all(e.org_id == org_id and e.details["run_id"] == run_id for e in entries)
    assert entries[-1].details["method"] == "template" and entries[-1].details["mode"] == "demo"


# ------------------------------------------------- the tool registry directly
def tool_context(db, project_id, title, agent_name):
    task = db.scalar(select(Task).where(Task.project_id == project_id, Task.title == title))
    agent = db.scalar(select(AIAgent).where(AIAgent.name == agent_name))
    agent_run = AgentRun(org_id=task.org_id, agent_id=agent.id, task_id=task.id, status="running", tool_calls=[])
    db.add(agent_run)
    db.flush()
    return ToolContext(db=db, org_id=task.org_id, agent=agent, task=task, run=agent_run)


def test_registry_denies_tools_outside_the_allow_list(session_factory, approved):
    with session_factory() as db:
        tc = tool_context(db, approved.id, DOCS, "DocsWriter Agent")
        denied = REGISTRY.call(tc, "request_deployment", {"environment": "production"})
        unknown = REGISTRY.call(tc, "run_shell", {"command": "rm -rf /"})
        assert (denied.status, unknown.status) == ("denied", "denied")
        assert [c["status"] for c in tc.run.tool_calls] == ["denied", "denied"]
        assert db.scalar(select(func.count()).select_from(ApprovalRequest).where(
            ApprovalRequest.kind == "sensitive_tool")) == 0

        other_org = db.scalar(select(Organization.id).where(Organization.slug == ORBIT_SLUG))
        mismatch = ToolContext(db=db, org_id=other_org, agent=tc.agent, task=tc.task, run=tc.run)
        assert REGISTRY.call(mismatch, "read_task_context").detail == "Organization mismatch"


def test_tools_only_work_on_the_runs_own_task(session_factory, approved):
    with session_factory() as db:
        tc = tool_context(db, approved.id, DOCS, "DocsWriter Agent")
        other_task = approved.tasks[BACKEND]
        saved = REGISTRY.call(tc, "save_task_artifact", {
            "kind": "doc", "content": "A valid document body for the test.", "task_id": other_task, "org_id": 2})
        assert saved.ok
        artifact = db.get(TaskArtifact, saved.output["artifact_id"])
        assert (artifact.task_id, artifact.org_id) == (tc.task.id, tc.org_id)  # extra arguments are ignored
        context = REGISTRY.call(tc, "read_task_context", {"task_id": other_task})
        assert context.output["task"]["title"] == DOCS
        REGISTRY.call(tc, "update_task_status", {"status": "review", "task_id": other_task})
        assert db.get(Task, other_task).status == "todo" and tc.task.status == "review"


def test_tool_arguments_are_validated(session_factory, approved):
    with session_factory() as db:
        tc = tool_context(db, approved.id, DOCS, "DocsWriter Agent")
        results = [
            REGISTRY.call(tc, "save_task_artifact", {"kind": "script", "content": "print('hello world') " * 3}),
            REGISTRY.call(tc, "save_task_artifact", {"kind": "doc", "content": "short"}),
            REGISTRY.call(tc, "save_task_artifact", {"kind": "doc", "content": 12345}),
            REGISTRY.call(tc, "update_task_status", {"status": "done"}),
            REGISTRY.call(tc, "update_task_status", {}),
        ]
        assert {r.status for r in results} == {"error"}
        assert "needs a human reviewer" in results[3].detail
        assert tc.task.status == "todo"
        assert db.scalar(select(func.count()).select_from(TaskArtifact)) == 0


def test_memory_search_stays_inside_the_organization(session_factory, approved):
    with session_factory() as db:
        tc = tool_context(db, approved.id, DOCS, "DocsWriter Agent")
        other_org = db.scalar(select(Organization.id).where(Organization.slug == ORBIT_SLUG))
        db.add(MemoryItem(org_id=tc.org_id, kind="lesson", title="Documentation lesson", content="Add screenshots."))
        db.add(MemoryItem(org_id=other_org, kind="lesson", title="Orbit documentation secret", content="Private."))
        db.flush()
        found = REGISTRY.call(tc, "search_memory", {"query": "documentation"}).output["results"]
        assert [m["title"] for m in found] == ["Documentation lesson"]
