"""Allocation engine + proposals API tests (temporary databases, no network)."""
from dataclasses import fields

import pytest
from sqlalchemy import func, select

from app.deps import RequestContext
from app.modules.allocation import engine
from app.modules.allocation.engine import Candidate, TaskNeed
from app.modules.allocation.service import load_candidates
from app.modules.audit.models import AuditLog
from app.modules.employees.models import Employee
from app.modules.evaluations.models import Evaluation
from app.modules.orgs.models import User
from app.modules.projects.models import Project
from app.modules.tasks.models import AssignmentProposal, Task
from tests.conftest import EMPLOYEE, MANAGER, ORBIT

GOAL = "Build a customer feedback portal with login and analytics by Friday."


def human(id, name, skills, availability=1.0, capacity=40, open_hours=0.0):
    return Candidate("human", id, name, {k.lower(): v for k, v in skills.items()}, availability, capacity, open_hours)


def agent(id, name, capabilities, active=True, open_hours=0.0):
    return Candidate("agent", id, name, {c.lower(): engine.AGENT_SKILL_LEVEL for c in capabilities},
                     1.0, engine.AGENT_CAPACITY_HOURS, open_hours, active)


AUTH = TaskNeed(1, "Implement user authentication", ["Security", "Python"], 10, "high")


# ------------------------------------------------------------- engine: score
def test_score_formula_matches_documented_example():
    s = engine.score_candidate(human(1, "Tomás García", {"Security": 5, "Python": 3}), AUTH)
    b = s.breakdown
    assert (b["skill_match"], b["capacity_after"], b["availability"]) == (0.8, 0.75, 1.0)
    assert b["contributions"] == {"skill_match": 0.44, "capacity_after": 0.188, "availability": 0.2}
    assert s.score == 0.828
    assert [x["coverage"] for x in b["skills"]] == [1.0, 0.6]


def test_weights_sum_to_one_and_scores_are_normalized():
    assert sum(engine.WEIGHTS.values()) == pytest.approx(1.0)
    for level in range(0, 6):
        for availability in (0.1, 0.5, 1.0):
            for open_hours in (0, 20, 100):
                s = engine.score_candidate(
                    human(1, "X", {"Security": level, "Python": 5}, availability, 40, open_hours), AUTH)
                b = s.breakdown
                assert 0 <= s.score <= 1
                assert all(0 <= b[k] <= 1 for k in ("skill_match", "capacity_after", "availability"))
                assert sum(b["contributions"].values()) == pytest.approx(s.score, abs=0.002)


def test_partial_skills_are_listed_as_missing():
    s = engine.score_candidate(human(1, "Diego", {"Python": 4}), AUTH)
    assert s.breakdown["skill_match"] == 0.4 and s.breakdown["missing_skills"] == ["Security"]
    assert "Missing: Security" in engine.explain(s, 1, s.score)


# -------------------------------------------------------- engine: exclusions
def test_hard_exclusion_rules():
    candidates = [
        human(1, "On leave", {"Security": 5, "Python": 5}, availability=0.0),
        human(2, "No skills", {"React": 5}),
        agent(3, "Paused agent", ["Security", "Python"], active=False),
        agent(4, "Half agent", ["Python"]),
        agent(5, "Full agent", ["Security", "Python"]),
        human(6, "Partial", {"Python": 2}),
    ]
    [result] = engine.allocate([AUTH], candidates)
    assert [s.candidate.name for s in result.ranked] == ["Full agent", "Partial"]
    assert result.excluded == {"agent inactive": 1, "agent lacks a required capability": 1,
                               "no matching skills": 1, "unavailable": 1}
    assert result.eligible_count == 2
    full_agent = result.ranked[0]
    assert full_agent.breakdown["skill_match"] == engine.AGENT_SKILL_LEVEL / 5
    assert "(AI agent)" in full_agent.explanation and "every required capability" in full_agent.explanation


def test_task_with_no_eligible_candidate():
    [result] = engine.allocate([AUTH], [human(1, "Designer", {"UI/UX Design": 5})])
    assert result.ranked == [] and result.eligible_count == 0


# ----------------------------------------------------------- engine: ranking
def test_over_capacity_candidate_ranked_after_candidates_with_room():
    task = TaskNeed(1, "Backend", ["Python", "FastAPI"], 16, "high")
    priya = human(1, "Priya", {"Python": 5, "FastAPI": 5}, open_hours=32)  # -> 120%
    diego = human(2, "Diego", {"Python": 4, "FastAPI": 4}, open_hours=8)  # -> 60%
    [result] = engine.allocate([task], [priya, diego])
    first, second = result.ranked
    assert second.score > first.score  # Priya scores higher...
    assert first.candidate.name == "Diego"  # ...but would be overloaded
    assert second.breakdown["over_capacity"] is True
    assert "ranked lower because this would exceed their weekly capacity" in second.explanation
    assert "Warning: this would exceed their weekly capacity" in second.explanation


def test_ties_prefer_people_then_name():
    task = TaskNeed(1, "Test plan", ["Testing/QA"], 6)
    tied = [agent(9, "A-bot", ["Testing/QA"]), human(8, "Zoe", {"Testing/QA": 4}), human(7, "Ben", {"Testing/QA": 4})]
    [result] = engine.allocate([task], tied)
    assert len({s.score for s in result.ranked}) == 1
    assert [s.candidate.name for s in result.ranked] == ["Ben", "Zoe", "A-bot"]


def test_balancing_spreads_work_across_equal_candidates():
    tasks = [TaskNeed(1, "T1", ["Python"], 20), TaskNeed(2, "T2", ["Python"], 20)]
    people = [human(1, "Ann", {"Python": 5}), human(2, "Bob", {"Python": 5})]
    r1, r2 = engine.allocate(tasks, people)
    assert r1.ranked[0].candidate.name != r2.ranked[0].candidate.name


def test_high_priority_tasks_are_allocated_first():
    low = TaskNeed(1, "Low first in plan", ["Python"], 20, "low")
    high = TaskNeed(2, "High second in plan", ["Python"], 20, "high")
    people = [human(1, "Ann", {"Python": 5}), human(2, "Bob", {"Python": 4})]
    r_low, r_high = engine.allocate([low, high], people)  # results come back in plan order
    assert (r_low.task.id, r_high.task.id) == (1, 2)
    assert r_high.ranked[0].candidate.name == "Ann"  # the stronger person goes to the high-priority task


def test_top_three_only():
    people = [human(i, f"P{i}", {"Python": 3}) for i in range(1, 7)]
    [result] = engine.allocate([TaskNeed(1, "T", ["Python"], 2)], people)
    assert len(result.ranked) == 3 and result.eligible_count == 6


def test_result_is_independent_of_input_order():
    people = [human(1, "Ann", {"Python": 5, "Security": 2}), human(2, "Bob", {"Security": 5}),
              agent(3, "Bot", ["Security", "Python"]), human(4, "Cy", {"Python": 3}, availability=0.5)]
    tasks = [AUTH, TaskNeed(2, "Py", ["Python"], 8)]

    def summary(results):
        return [[(s.candidate.type, s.candidate.id, s.score) for s in r.ranked] for r in results]

    assert summary(engine.allocate(tasks, people)) == summary(engine.allocate(tasks, list(reversed(people))))


def test_engine_inputs_contain_no_evaluation_or_personal_data():
    assert {f.name for f in fields(Candidate)} == {
        "type", "id", "name", "skills", "availability", "capacity_hours", "open_hours", "active"}


# -------------------------------------------------------------------- API
def create_project(client):
    res = client.post("/api/projects", headers=MANAGER, json={"goal_text": GOAL})
    assert res.status_code == 201, res.text
    return res.json()


def proposals_by_title(client, project_id, headers=MANAGER):
    body = client.get(f"/api/projects/{project_id}/proposals", headers=headers).json()
    return body, {t["title"]: t for t in body["tasks"]}


def test_creation_proposes_but_never_assigns(client):
    project = create_project(client)
    assert project["pipeline_stage"] == "request_approval"
    assert all(t["assignee_id"] is None for t in project["tasks"])
    body, tasks = proposals_by_title(client, project["id"])
    assert body["method"] == engine.METHOD and body["weights"] == engine.WEIGHTS
    assert "no AI" in body["explanation_source"]
    for t in tasks.values():
        assert 1 <= len(t["proposals"]) <= 3
        assert [p["rank"] for p in t["proposals"]] == list(range(1, len(t["proposals"]) + 1))
        assert all(p["status"] == "proposed" for p in t["proposals"])
        assert t["assignee_id"] is None and t["needs_manual_assignment"] is False
        assert t["eligible_count"] >= len(t["proposals"]) and "unavailable" in t["excluded"]


def test_expected_recommendations_on_seeded_team(client):
    project = create_project(client)
    _, tasks = proposals_by_title(client, project["id"])

    def top(title):
        return [p["candidate_name"] for p in tasks[title]["proposals"]]

    assert top("Implement user authentication")[0] == "Tomás García"
    assert top("Implement backend services")[0] == "Diego Martinez"  # Priya would be at 120%
    assert top("Design user interface") == ["Kwame Mensah", "Marcus Chen"]
    assert top("Write test plan and test cases")[:2] == ["Ben Oduya", "QA Planner Agent"]  # tie -> person first
    docs = tasks["Write user and API documentation"]["proposals"][0]
    assert (docs["candidate_name"], docs["candidate_type"]) == ("DocsWriter Agent", "agent")
    everyone = {p["candidate_name"] for t in tasks.values() for p in t["proposals"]}
    assert "Olivia Brown" not in everyone  # availability 0
    auth = tasks["Implement user authentication"]["proposals"][0]
    assert auth["score"] == 0.828 and auth["explanation"].startswith("Recommended: Tomás García, score 0.83.")


def test_documented_priya_overload_example(client, session_factory):
    """docs/ALLOCATION.md: authentication would take Priya to (24 + 8 + 10) / 40 = 105%."""
    create_project(client)
    with session_factory() as db:
        manager = db.scalar(select(User).where(User.demo_key == "manager"))
        ctx = RequestContext(org_id=manager.org_id, user_id=manager.id, role="manager", employee_id=manager.employee_id)
        tasks = db.scalars(select(Task).where(Task.org_id == ctx.org_id, Task.assignee_id.is_(None))
                           .order_by(Task.id)).all()
        needs = [TaskNeed(t.id, t.title, t.required_skills, t.estimated_hours, t.priority) for t in tasks]
        results = engine.allocate(needs, load_candidates(db, ctx), top_n=50)
    auth = next(r for r in results if r.task.title == "Implement user authentication")
    priya = next(s for s in auth.ranked if s.candidate.name == "Priya Sharma")
    assert priya.breakdown["load_after"] == 1.05 and priya.breakdown["over_capacity"] is True


def test_proposals_are_org_isolated(client):
    project = create_project(client)
    _, tasks = proposals_by_title(client, project["id"])
    names = {p["candidate_name"] for t in tasks.values() for p in t["proposals"]}
    assert not any(n.startswith("Orbit") for n in names)
    assert client.get(f"/api/projects/{project['id']}/proposals", headers=ORBIT).status_code == 404
    assert client.post(f"/api/projects/{project['id']}/allocate", headers=ORBIT).status_code == 404


def test_roles_for_allocation_endpoints(client):
    project = create_project(client)
    assert client.get(f"/api/projects/{project['id']}/proposals", headers=EMPLOYEE).status_code == 200
    assert client.post(f"/api/projects/{project['id']}/allocate", headers=EMPLOYEE).status_code == 403
    assert client.post(f"/api/projects/{project['id']}/allocate").status_code == 401


def count_proposals(session_factory):
    with session_factory() as db:
        return db.scalar(select(func.count()).select_from(AssignmentProposal))


def test_reallocation_replaces_proposals_without_duplicates(client, session_factory):
    # Note: SQLite may reuse the ids of deleted rows, so we check (task, rank) uniqueness, not ids.
    project = create_project(client)
    first_count = count_proposals(session_factory)
    for _ in range(2):  # repeated submissions must not pile up proposals
        assert client.post(f"/api/projects/{project['id']}/allocate", headers=MANAGER).status_code == 200
    assert count_proposals(session_factory) == first_count
    with session_factory() as db:
        distinct = db.execute(select(AssignmentProposal.task_id, AssignmentProposal.rank).distinct()).all()
    assert len(distinct) == first_count  # exactly one proposal per (task, rank)
    with session_factory() as db:
        runs = db.scalar(select(func.count()).select_from(AuditLog).where(
            AuditLog.action == "project.allocated", AuditLog.entity_id == project["id"]))
    assert runs == 3  # creation + 2 re-runs, each audited


def test_reallocation_blocked_after_approval_requested(client, session_factory):
    project = create_project(client)
    with session_factory() as db:
        db.get(Project, project["id"]).pipeline_stage = "awaiting_approval"
        db.commit()
        seeded = db.scalar(select(Project).where(Project.title == "Mobile App v2 Maintenance"))
    assert client.post(f"/api/projects/{project['id']}/allocate", headers=MANAGER).status_code == 409
    assert client.post(f"/api/projects/{seeded.id}/allocate", headers=MANAGER).status_code == 409


def test_failed_reallocation_rolls_back(client, session_factory, monkeypatch):
    import app.modules.allocation.service as allocation_service

    project = create_project(client)
    before = sorted(p["id"] for t in proposals_by_title(client, project["id"])[1].values() for p in t["proposals"])
    real_record = allocation_service.audit.record

    def failing_record(db, **kw):
        if kw["action"] == "project.allocated":
            raise RuntimeError("simulated failure after old proposals were deleted and new ones added")
        return real_record(db, **kw)

    monkeypatch.setattr(allocation_service.audit, "record", failing_record)
    with pytest.raises(RuntimeError, match="simulated failure"):
        client.post(f"/api/projects/{project['id']}/allocate", headers=MANAGER)
    monkeypatch.undo()
    after = sorted(p["id"] for t in proposals_by_title(client, project["id"])[1].values() for p in t["proposals"])
    assert after == before
    assert client.get(f"/api/projects/{project['id']}", headers=MANAGER).json()["pipeline_stage"] == "request_approval"


def test_past_evaluations_do_not_influence_allocation(client, session_factory):
    project = create_project(client)
    _, tasks = proposals_by_title(client, project["id"])
    before = {t: [(p["candidate_name"], p["score"]) for p in v["proposals"]] for t, v in tasks.items()}
    with session_factory() as db:
        tomas = db.scalar(select(Employee).where(Employee.name == "Tomás García"))
        task = db.scalar(select(Task).where(Task.title == "Fix payment API timeout"))
        db.add(Evaluation(org_id=tomas.org_id, task_id=task.id, subject_type="human", subject_id=tomas.id,
                          dimensions={}, overall=0.05, overall_status="scored", summary="very poor"))
        db.commit()
    res = client.post(f"/api/projects/{project['id']}/allocate", headers=MANAGER).json()
    after = {t["title"]: [(p["candidate_name"], p["score"]) for p in t["proposals"]] for t in res["tasks"]}
    assert after == before


def test_allocation_is_audited_with_reasons(client, session_factory):
    project = create_project(client)
    with session_factory() as db:
        entry = db.scalar(select(AuditLog).where(AuditLog.action == "project.allocated",
                                                 AuditLog.entity_id == project["id"]))
    assert entry.details["method"] == engine.METHOD
    assert len(entry.details["tasks"]) == 9
    assert all("excluded" in v and "eligible" in v for v in entry.details["tasks"].values())


def test_allocation_does_not_change_workload(client):
    before = client.get("/api/dashboard", headers=MANAGER).json()["kpis"]["avg_workload"]
    create_project(client)
    assert client.get("/api/dashboard", headers=MANAGER).json()["kpis"]["avg_workload"] == before
