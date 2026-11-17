"""Evaluation tests (temporary databases, no network).

Covers: the scoring rules, "insufficient evidence", no forbidden inputs,
automatic creation on acceptance, privacy, manager decisions, duplicates,
roles, organization isolation, rollback and audit logging.
"""
from dataclasses import fields
from datetime import datetime, timedelta

import pytest
from sqlalchemy import func, select

from app.modules.agents.models import AIAgent
from app.modules.audit.models import AuditLog
from app.modules.employees.models import Employee
from app.modules.evaluations import engine
from app.modules.evaluations import service as evaluation_service
from app.modules.evaluations.engine import EvidenceInputs
from app.modules.evaluations.models import Evaluation
from app.modules.tasks.models import Task, TaskReview
from tests.conftest import EMPLOYEE, MANAGER, ORBIT
from tests.test_task_workflow import (
    BACKEND, REQUIREMENTS, TEST_PLAN, approve_project, lookup, review, start, submit, task_view, to_review)

DUE = datetime(2026, 12, 4, 23, 59)


def inputs(**overrides) -> EvidenceInputs:
    base = dict(subject_type="human", task_title="Build API", subject_name="Priya", accepted_rating=4,
                review_count=1, rework_count=0, due_date=DUE, completed_at=DUE - timedelta(days=1))
    return EvidenceInputs(**{**base, **overrides})


def count(session_factory, model, *where):
    with session_factory() as db:
        return db.scalar(select(func.count()).select_from(model).where(*where))


@pytest.fixture
def approved(client, session_factory):
    return approve_project(client, session_factory, {
        BACKEND: ("human", lookup(session_factory, Employee, "Aisha Okonkwo")),
        TEST_PLAN: ("agent", lookup(session_factory, AIAgent, "QA Planner Agent")),
    })


def decide(client, evaluation_id, decision, note=None, adjusted=None, headers=MANAGER):
    body = {"decision": decision, **({"note": note} if note is not None else {}),
            **({"adjusted_overall": adjusted} if adjusted is not None else {})}
    return client.post(f"/api/evaluations/{evaluation_id}/review", headers=headers, json=body)


def accept_humans_task(client, task_id, rating=4, comment="Good"):
    to_review(client, task_id)
    assert review(client, task_id, rating, "accepted", comment).status_code == 200


# ------------------------------------------------------------------- engine
def test_scores_follow_the_documented_rules():
    result = engine.evaluate(inputs())
    d = result["dimensions"]
    assert (d["quality"]["score"], d["timeliness"]["score"], d["rework"]["score"]) == (0.8, 1.0, 1.0)
    assert result["overall"] == 0.9 and result["overall_status"] == "scored"  # 0.5*0.8 + 0.25*1 + 0.25*1
    assert d["quality"]["evidence"] == ["The reviewer rated the accepted work 4/5."]
    assert all(dim["evidence"] for dim in d.values())  # every score cites its evidence
    assert "reliability" not in d  # people have no agent-only dimension


def test_lateness_and_rework_lower_the_score():
    late = engine.evaluate(inputs(completed_at=DUE + timedelta(days=2, hours=1), rework_count=1, review_count=2))
    assert late["dimensions"]["timeliness"]["score"] == 0.4  # 3 started days late, 0.2 each
    assert "3 days after the due date" in late["dimensions"]["timeliness"]["evidence"][0]
    assert late["dimensions"]["rework"]["score"] == 0.7
    assert [engine.evaluate(inputs(rework_count=n, review_count=n + 1))["dimensions"]["rework"]["score"]
            for n in (0, 1, 2, 3, 7)] == [1.0, 0.7, 0.4, 0.2, 0.2]
    assert engine.evaluate(inputs(completed_at=DUE + timedelta(days=30)))["dimensions"]["timeliness"]["score"] == 0.0


def test_missing_evidence_is_reported_not_invented():
    no_due = engine.evaluate(inputs(due_date=None))
    assert no_due["dimensions"]["timeliness"] == {
        "score": None, "status": "insufficient_evidence", "weight": 0.25,
        "evidence": ["No due date is recorded, so timeliness can't be judged."]}
    assert no_due["overall"] == 0.87  # (0.5*0.8 + 0.25*1.0) / 0.75: weights re-scaled to the evidence that exists
    assert "no evidence for: timeliness" in no_due["summary"]

    unreviewed = engine.evaluate(inputs(accepted_rating=None, review_count=0))
    assert unreviewed["overall"] is None and unreviewed["overall_status"] == "insufficient_evidence"
    assert "no overall score was produced" in unreviewed["summary"]


def test_agents_get_a_reliability_dimension_from_their_runs():
    result = engine.evaluate(inputs(subject_type="agent", subject_name="QA Planner Agent", runs_ok=1, runs_failed=1))
    assert result["dimensions"]["reliability"]["score"] == 0.5
    assert result["overall"] == 0.82  # 0.4*0.8 + 0.2*1 + 0.2*1 + 0.2*0.5
    assert engine.evaluate(inputs(subject_type="agent"))["dimensions"]["reliability"]["status"] == "insufficient_evidence"


def test_engine_is_deterministic_normalized_and_takes_no_forbidden_inputs():
    assert engine.evaluate(inputs()) == engine.evaluate(inputs())
    for rating in range(1, 6):
        for days in (-5, 0, 1, 9):
            for rework in (0, 1, 5):
                r = engine.evaluate(inputs(accepted_rating=rating, completed_at=DUE + timedelta(days=days),
                                           rework_count=rework, review_count=rework + 1))
                assert 0 <= r["overall"] <= 1
    names = {f.name for f in fields(EvidenceInputs)}
    assert names == {"subject_type", "task_title", "subject_name", "accepted_rating", "review_count", "rework_count",
                     "due_date", "completed_at", "runs_ok", "runs_failed", "estimated_hours", "priority"}
    # context-only fields never change the result; speed and output length are not inputs at all
    assert engine.evaluate(inputs(estimated_hours=1, priority="low")) == engine.evaluate(inputs(estimated_hours=80, priority="high"))
    assert sum(engine.WEIGHTS["human"].values()) == pytest.approx(1) and sum(engine.WEIGHTS["agent"].values()) == pytest.approx(1)


# ------------------------------------------------- created when work is accepted
def test_accepting_a_task_creates_a_pending_evaluation(client, session_factory, approved):
    accept_humans_task(client, approved.tasks[REQUIREMENTS], rating=4)
    ev = task_view(client, approved.id, REQUIREMENTS)["evaluation"]
    assert (ev["subject_name"], ev["subject_type"], ev["review_status"]) == ("Mei Lin", "human", "pending_review")
    assert (ev["overall_status"], ev["overall"], ev["final_overall"]) == ("scored", 0.87, 0.87)  # no due date set
    assert ev["dimensions"]["timeliness"]["status"] == "insufficient_evidence"
    assert ev["dimensions"]["rework"]["evidence"] == ["Accepted without being sent back."]
    assert "Not an automated employment decision" in ev["disclaimer"] and "no AI" in ev["method_label"]
    assert ev["context"] == {"estimated_hours": 6.0, "priority": "high"}
    with session_factory() as db:
        stored = db.scalar(select(Evaluation))
        entry = db.scalar(select(AuditLog).where(AuditLog.action == "evaluation.generated"))
    assert stored.inputs_snapshot["inputs"]["accepted_rating"] == 4  # inputs kept so the result can be reproduced
    assert entry.details["evaluation_id"] == stored.id and entry.actor_type == "system"


def test_rework_and_agent_runs_are_reflected(client, approved):
    backend = approved.tasks[BACKEND]
    start(client, backend, headers=EMPLOYEE)
    submit(client, backend, headers=EMPLOYEE)
    review(client, backend, 2, "rework", "Add pagination")
    submit(client, backend, headers=EMPLOYEE)
    review(client, backend, 5, "accepted")
    ev = task_view(client, approved.id, BACKEND)["evaluation"]
    assert (ev["dimensions"]["quality"]["score"], ev["dimensions"]["rework"]["score"]) == (1.0, 0.7)
    assert ev["dimensions"]["rework"]["evidence"] == ["Sent back 1 time before acceptance."]

    plan = approved.tasks[TEST_PLAN]
    client.post(f"/api/tasks/{plan}/run-agent", headers=MANAGER)
    review(client, plan, 4, "accepted")
    agent_ev = task_view(client, approved.id, TEST_PLAN)["evaluation"]
    assert agent_ev["subject_type"] == "agent" and agent_ev["dimensions"]["reliability"]["score"] == 1.0
    assert agent_ev["dimensions"]["reliability"]["evidence"] == ["1 of 1 agent run on this task finished without failing."]


def test_done_task_without_a_review_gets_insufficient_evidence_once(client, session_factory):
    with session_factory() as db:
        seeded = db.scalar(select(Task).where(Task.title == "Update API changelog"))  # seeded as done, never reviewed
        open_task = db.scalar(select(Task).where(Task.title == "Fix payment API timeout"))
    first = client.post(f"/api/tasks/{seeded.id}/evaluate", headers=MANAGER)
    assert first.status_code == 200
    body = first.json()
    assert (body["overall_status"], body["overall"], body["final_overall"]) == ("insufficient_evidence", None, None)
    assert body["dimensions"]["timeliness"]["status"] == "scored"  # the only dimension with evidence
    again = client.post(f"/api/tasks/{seeded.id}/evaluate", headers=MANAGER)
    assert again.json()["id"] == body["id"] and count(session_factory, Evaluation) == 1  # never duplicated

    assert client.post(f"/api/tasks/{open_task.id}/evaluate", headers=MANAGER).status_code == 409  # not done
    assert client.post(f"/api/tasks/{seeded.id}/evaluate", headers=EMPLOYEE).status_code == 403
    assert client.post(f"/api/tasks/{seeded.id}/evaluate", headers=ORBIT).status_code == 404
    # A score can't be invented where evidence is missing
    assert decide(client, body["id"], "adjust", "I think it was fine", 0.9).status_code == 422
    assert decide(client, body["id"], "accept").status_code == 200


def test_failed_evaluation_rolls_back_the_acceptance(client, session_factory, approved, monkeypatch):
    task_id = approved.tasks[REQUIREMENTS]
    to_review(client, task_id)

    def explode(*args, **kwargs):
        raise RuntimeError("simulated evaluator failure")

    monkeypatch.setattr(evaluation_service.engine, "evaluate", explode)
    with pytest.raises(RuntimeError, match="simulated evaluator failure"):
        review(client, task_id, 4, "accepted")
    monkeypatch.undo()
    assert task_view(client, approved.id, REQUIREMENTS)["status"] == "review"
    assert count(session_factory, TaskReview) == 0 and count(session_factory, Evaluation) == 0


# ------------------------------------------------------------------ privacy
def test_evaluations_are_private_to_managers_and_the_person_evaluated(client, session_factory, approved):
    accept_humans_task(client, approved.tasks[REQUIREMENTS])  # Mei
    start(client, approved.tasks[BACKEND], headers=EMPLOYEE)
    submit(client, approved.tasks[BACKEND], headers=EMPLOYEE)
    review(client, approved.tasks[BACKEND], 5, "accepted")  # Aisha (the employee demo user)
    client.post(f"/api/tasks/{approved.tasks[TEST_PLAN]}/run-agent", headers=MANAGER)
    review(client, approved.tasks[TEST_PLAN], 4, "accepted")  # an AI agent

    assert {e["subject_name"] for e in client.get("/api/evaluations", headers=MANAGER).json()} == {
        "Mei Lin", "Aisha Okonkwo", "QA Planner Agent"}
    assert {e["subject_name"] for e in client.get("/api/evaluations", headers=EMPLOYEE).json()} == {
        "Aisha Okonkwo", "QA Planner Agent"}  # her own and the agent's, not Mei's
    hidden = task_view(client, approved.id, REQUIREMENTS, headers=EMPLOYEE)
    assert hidden["evaluation"] is None and hidden["evaluation_hidden"] is True
    assert task_view(client, approved.id, BACKEND, headers=EMPLOYEE)["evaluation"]["overall"] is not None
    assert client.get("/api/evaluations", headers=ORBIT).json() == []
    assert client.get("/api/evaluations").status_code == 401

    aisha = lookup(session_factory, Employee, "Aisha Okonkwo")
    own_profile = client.get(f"/api/employees/{aisha}", headers=EMPLOYEE).json()
    assert len(own_profile["evaluations"]) == 1 and own_profile["evaluations"][0]["review_status"] == "pending_review"
    mei = lookup(session_factory, Employee, "Mei Lin")
    assert client.get(f"/api/employees/{mei}", headers=EMPLOYEE).json()["evaluations"] is None


# -------------------------------------------------------- manager decisions
def test_manager_accepts_adjusts_or_dismisses_with_reasons(client, session_factory, approved):
    accept_humans_task(client, approved.tasks[REQUIREMENTS])
    start(client, approved.tasks[BACKEND], headers=EMPLOYEE)
    submit(client, approved.tasks[BACKEND], headers=EMPLOYEE)
    review(client, approved.tasks[BACKEND], 5, "accepted")
    client.post(f"/api/tasks/{approved.tasks[TEST_PLAN]}/run-agent", headers=MANAGER)
    review(client, approved.tasks[TEST_PLAN], 4, "accepted")
    by_name = {e["subject_name"]: e for e in client.get("/api/evaluations", headers=MANAGER).json()}
    mei, aisha, agent = by_name["Mei Lin"]["id"], by_name["Aisha Okonkwo"]["id"], by_name["QA Planner Agent"]["id"]

    accepted = decide(client, mei, "accept")
    assert accepted.status_code == 200
    assert (accepted.json()["review_status"], accepted.json()["reviewed_by_name"]) == ("accepted", "Elena Petrova")
    for _ in range(2):  # duplicates
        assert decide(client, mei, "accept").status_code == 409
    assert decide(client, mei, "dismiss", "changed my mind").status_code == 409

    for bad in (("adjust", None, 0.5), ("adjust", "too generous", None), ("adjust", "x", 1.5),
                ("dismiss", None, None), ("accept", None, 0.5), ("promote", None, None)):
        assert decide(client, aisha, *bad).status_code == 422, bad
    adjusted = decide(client, aisha, "adjust", "The rework was caused by a late requirement change", 0.95)
    body = adjusted.json()
    assert (body["review_status"], body["final_overall"], body["manager_note"]) == (
        "adjusted", 0.95, "The rework was caused by a late requirement change")
    assert body["overall"] == by_name["Aisha Okonkwo"]["overall"]  # the system's score is kept beside the adjustment

    dismissed = decide(client, agent, "dismiss", "Template output, not worth scoring")
    assert dismissed.json()["review_status"] == "dismissed"
    assert [e["review_status"] for e in client.get("/api/evaluations", headers=MANAGER,
                                                    params={"review_status": "pending_review"}).json()] == []
    with session_factory() as db:
        actions = sorted(db.scalars(select(AuditLog.action).where(AuditLog.action.like("evaluation.%"))).all())
    assert actions == ["evaluation.accepted", "evaluation.adjusted", "evaluation.dismissed"] + ["evaluation.generated"] * 3


def test_only_managers_decide_and_never_about_themselves(client, session_factory, approved):
    accept_humans_task(client, approved.tasks[REQUIREMENTS])
    evaluation_id = client.get("/api/evaluations", headers=MANAGER).json()[0]["id"]
    assert decide(client, evaluation_id, "accept", headers=EMPLOYEE).status_code == 403
    assert decide(client, evaluation_id, "accept", headers={}).status_code == 401
    assert decide(client, evaluation_id, "accept", headers=ORBIT).status_code == 404
    assert decide(client, 999999, "accept").status_code == 404

    with session_factory() as db:  # an evaluation whose subject is the manager herself
        stored = db.get(Evaluation, evaluation_id)
        stored.subject_id = lookup(session_factory, Employee, "Elena Petrova")
        db.commit()
    own = decide(client, evaluation_id, "accept")
    assert own.status_code == 403 and "your own work" in own.json()["detail"]
    assert count(session_factory, Evaluation, Evaluation.review_status == "pending_review") == 1
