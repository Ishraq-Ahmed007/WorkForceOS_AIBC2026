"""Agent core tests (temporary databases, no network or model calls).

Covers the one tool registry, the eight-step cap, proposal/confirm/apply,
idempotent apply, stale-card safety, monthly allowance fallback, redacted run
log, workspace isolation and permissions.
"""
import pytest
from sqlalchemy import func, select

from app.config import get_settings
from app.core import permissions as P
from app.modules.audit.models import AuditLog
from app.modules.assistant import service, tools
from app.modules.assistant.models import ActionCard, AgentRun
from app.modules.assistant.tools import ALL_MODEL_ACTORS, ToolForbidden
from app.modules.employees.models import Employee
from app.modules.tasks.models import Task
from tests.conftest import EMPLOYEE, MANAGER, ORBIT, ctx_of, create_sample_project
from tests.test_task_workflow import assign, lookup

TASK_TITLE = "Card test task"


def new_task(client, session_factory, title=TASK_TITLE):
    project = create_sample_project(client, tasks=[
        {"title": title, "required_skills": [], "estimated_hours": 2}], suggest=False)
    task_id = project["tasks"][0]["id"]
    person_id = lookup(session_factory, Employee, "Priya Sharma")
    return project["id"], task_id, person_id


def propose(session_factory, task_id, employee_id, key="card-test-1", reason=None):
    """A fake specialist proposes through the registry. No direct write to task tables."""
    with session_factory() as db:
        ctx = ctx_of(db, "manager")
        run = service.start_run(db, ctx, "screen", "assign-task")
        tool_input = {
            "run_id": run.id, "task_id": task_id, "employee_id": employee_id, "reason": reason or "Best fit",
            "idempotency_key": key, "summary": "Assign Priya Sharma to this task", "citations": ["task:title"],
        }
        result = tools.execute(db, ctx, "propose_task_assignment", "axis", tool_input)
        service.record_step(db, ctx, run, "propose_task_assignment", "propose",
                            tool_input, result.model_dump(mode="json"))
        service.finish_run(db, ctx, run, [result.card_id])
        assert ctx.can(P.PROJECTS_MANAGE)
        db.commit()
        return run.id, result.card_id


def decision(client, action, card_id, headers=MANAGER, body=None):
    return client.post(f"/api/agent/cards/{card_id}/{action}", headers=headers,
                       json=body if body is not None else {})


# ------------------------------------------------------------------ registry
def test_only_the_executor_can_reach_the_single_commit_tool(client, session_factory):
    with session_factory() as db:
        ctx = ctx_of(db, "manager")
        commits = tools.registry().commit_tools()
        assert len(commits) == 1 and commits[0].name == "apply_card" and commits[0].kind == "commit"

        for actor in ALL_MODEL_ACTORS:
            available = tools.registry().for_actor(actor)
            assert available, f"{actor} has no tools"
            assert all(spec.kind != "commit" for spec in available)
            assert "apply_card" not in [spec.name for spec in available]
            with pytest.raises(ToolForbidden):
                tools.execute(db, ctx, "apply_card", actor, {"card_id": 1})


def test_tool_schemas_are_declared_for_every_registered_tool(client):
    for spec in tools.registry().all():
        assert spec.kind in ("read", "compute", "propose", "commit")
        assert spec.input_schema.model_fields and spec.output_schema.model_fields
        assert spec.description
        if spec.kind != "commit":
            assert spec.specialists


# -------------------------------------------------------------- happy path
def test_fake_specialist_proposes_confirm_apply_and_second_apply_is_harmless(client, session_factory):
    project_id, task_id, person_id = new_task(client, session_factory)
    run_id, card_id = propose(session_factory, task_id, person_id,
                              reason="Contact me@example.com about this", key="card-happy-1")

    cards = client.get("/api/agent/cards", headers=MANAGER).json()
    assert [c["id"] for c in cards] == [card_id]
    assert cards[0]["status"] == "proposed" and cards[0]["run_id"] == run_id
    assert "me@example.com" not in str(cards)  # redacted before it reached the run log

    confirmed = decision(client, "confirm", card_id)
    assert confirmed.status_code == 200 and confirmed.json()["status"] == "confirmed"

    applied = decision(client, "apply", card_id)
    assert applied.status_code == 200, applied.text
    assert applied.json()["changed"] is True and applied.json()["status"] == "applied"

    detail = client.get(f"/api/projects/{project_id}", headers=MANAGER).json()
    target = next(t for t in detail["tasks"] if t["title"] == TASK_TITLE)
    assert target["assignee_id"] == person_id

    again = decision(client, "apply", card_id)
    assert again.status_code == 200 and again.json()["changed"] is False
    assert "already applied once" in again.json()["message"]

    runs = client.get("/api/agent/runs", headers=MANAGER).json()
    assert len(runs) == 1 and runs[0]["status"] == "completed" and runs[0]["step_count"] == 1
    assert runs[0]["card_ids"] == [card_id]

    with session_factory() as db:
        saves = db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "card.applied"))
        assert saves == 1  # a second apply changes nothing and writes no audit entry


def test_executor_rechecks_the_task_and_fails_a_stale_card_safely(client, session_factory):
    project_id, task_id, person_id = new_task(client, session_factory)
    _, card_id = propose(session_factory, task_id, person_id, key="card-stale-1")
    assert decision(client, "confirm", card_id).status_code == 200

    other = lookup(session_factory, Employee, "Mei Lin")
    assert assign(client, task_id, other).status_code == 200

    res = decision(client, "apply", card_id)
    assert res.status_code == 409 and "Nothing was saved" in res.json()["detail"]

    with session_factory() as db:
        card = db.get(ActionCard, card_id)
        task = db.get(Task, task_id)
        assert card.status == "failed" and "assigned already" in card.failure_reason
        assert task.assignee_id == other  # the direct assignment is the only change


# ------------------------------------------------------------------- limits
def test_ninth_tool_step_is_refused_and_the_run_is_marked_limited(client, session_factory):
    with session_factory() as db:
        ctx = ctx_of(db, "manager")
        run = service.start_run(db, ctx, "chat", "step-limit")
        for n in range(8):
            service.record_step(db, ctx, run, "read_task", "read", {"task_id": 1}, {"id": 1})
        with pytest.raises(service.StepLimitExceeded) as caught:
            service.record_step(db, ctx, run, "read_task", "read", {"task_id": 1}, {"id": 1})
        assert "8 tool steps" in str(caught.value)
        db.commit()
        assert (run.step_count, run.status) == (8, "limited")
        assert "8 tool steps" in run.fallback_reason
        assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "agent.run_limited")) == 1


def test_allowance_exhaustion_falls_back_to_rules_and_says_so(monkeypatch, client, session_factory):
    monkeypatch.setattr(get_settings(), "ai_allowance_business", 3)  # the sample workspace is on Business
    new_task(client, session_factory)
    with session_factory() as db:
        ctx = ctx_of(db, "manager")
        run = service.start_run(db, ctx, "worker", "allowance")
        person_id = db.scalar(select(Employee.id).where(Employee.name == "Priya Sharma"))
        task_id = db.scalar(select(Task.id).where(Task.title == TASK_TITLE))
        cards = [service.propose_card(
            db, ctx, run_id=run.id, kind="task.assign",
            payload={"task_id": task_id, "employee_id": person_id, "reason": "Rules"},
            summary="Assign Priya Sharma", citations=[], proposed_by="axis", idempotency_key=f"allow-{i}")
            for i in range(4)]
        db.commit()
        assert [c.used_rules_fallback for c in cards] == [False, False, False, True]
        assert "used all 3 AI actions" in cards[3].fallback_reason
        assert "used all 3 AI actions" in run.fallback_reason


# ------------------------------------------------------------- run log only
def test_run_log_is_manager_only_and_redacts_secrets(client, session_factory):
    with session_factory() as db:
        ctx = ctx_of(db, "manager")
        run = service.start_run(db, ctx, "mcp", "redaction")
        service.record_step(db, ctx, run, "read_task", "read",
                            {"note": "password=hunter2 sk-abcdefghijkl me@example.com +8801712345678"},
                            {"echo": "password=hunter2"})
        db.commit()

    assert client.get("/api/agent/runs", headers=EMPLOYEE).status_code == 403
    assert client.get("/api/agent/cards", headers=EMPLOYEE).status_code == 403
    body = client.get("/api/agent/runs", headers=MANAGER).json()
    text = str(body)
    assert "[redacted]" in text
    for secret in ("hunter2", "sk-abcdefghijkl", "me@example.com", "01712345678"):
        assert secret not in text


# --------------------------------------------------------- isolation/permission
def test_other_workspaces_and_members_cannot_decide_on_a_card(client, session_factory):
    project_id, task_id, person_id = new_task(client, session_factory)
    _, card_id = propose(session_factory, task_id, person_id, key="card-scope-1")

    other_cards = client.get("/api/agent/cards", headers=ORBIT).json()
    assert card_id not in [c["id"] for c in other_cards]
    for action, body in (("confirm", {}), ("reject", {"reason": "Security sweep"}), ("apply", {})):
        assert decision(client, action, card_id, headers=ORBIT, body=body).status_code == 404
        assert decision(client, action, card_id, headers=EMPLOYEE, body=body).status_code == 403

    with session_factory() as db:
        card = db.get(ActionCard, card_id)
        assert card.status == "proposed" and db.get(Task, task_id).assignee_id is None
