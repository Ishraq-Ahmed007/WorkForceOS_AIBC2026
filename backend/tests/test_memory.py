"""Organizational memory tests (temporary databases, no network).

Covers: lessons only from accepted work, stored fields, privacy and redaction,
one lesson per task (also under concurrent requests), search relevance and
filters, missing results, organization isolation, permissions, archiving,
agents learning from earlier work, rollback and the migration itself.
"""
import threading
from datetime import date, timedelta

import pytest
from alembic import command
from sqlalchemy import func, inspect, select, text
from sqlalchemy.exc import IntegrityError

from app.db import make_engine
from app.deps import RequestContext
from app.modules.agents.models import AIAgent
from app.modules.audit.models import AuditLog
from app.modules.employees.models import Employee
from app.modules.memory import service as memory_service
from app.modules.memory.lessons import DEMO_NOTICE, DeliveredDoc, LessonInputs, build_lesson, takeaways
from app.modules.memory.models import MemoryItem
from app.modules.memory.redaction import REDACTED, redact
from app.modules.memory.search import KeywordMemorySearch, MemoryFilters, query_terms
from app.modules.orgs.models import Organization, User
from app.modules.projects.models import Project
from app.modules.tasks.models import Task
from app.seed import ORBIT_SLUG
from tests.conftest import EMPLOYEE, MANAGER, ORBIT, alembic_config
from tests.test_task_workflow import (
    BACKEND, REQUIREMENTS, TEST_PLAN, approve_project, lookup, review, start, submit, to_review)

CHANGELOG = "Update API changelog"  # seeded as done, never reviewed


# ------------------------------------------------------------------ helpers
def count(session_factory, model, *where):
    with session_factory() as db:
        return db.scalar(select(func.count()).select_from(model).where(*where))


def ctx_for(session_factory, demo_key="manager") -> RequestContext:
    with session_factory() as db:
        u = db.scalar(select(User).where(User.demo_key == demo_key))
        return RequestContext(org_id=u.org_id, user_id=u.id, role=u.role, employee_id=u.employee_id)


def search(client, headers=MANAGER, **params):
    res = client.get("/api/memory", headers=headers, params=params)
    assert res.status_code == 200, res.text
    return res.json()


def accept(client, task_id, lesson=None, rating=4, comment=None):
    body = {"rating": rating, "outcome": "accepted",
            **({"lesson": lesson} if lesson is not None else {}), **({"comment": comment} if comment else {})}
    return client.post(f"/api/tasks/{task_id}/review", headers=MANAGER, json=body)


@pytest.fixture
def approved(client, session_factory):
    return approve_project(client, session_factory, {
        BACKEND: ("human", lookup(session_factory, Employee, "Aisha Okonkwo")),
        TEST_PLAN: ("agent", lookup(session_factory, AIAgent, "QA Planner Agent")),
    })


def seeded_task_id(session_factory, title=CHANGELOG):
    with session_factory() as db:
        return db.scalar(select(Task.id).where(Task.title == title))


def add_orbit_lesson(session_factory, title="Orbit ledger reconciliation lesson", content="Reconcile ledgers nightly."):
    with session_factory() as db:
        orbit = db.scalar(select(Organization.id).where(Organization.slug == ORBIT_SLUG))
        item = MemoryItem(org_id=orbit, kind="lesson", title=title, content=content, source_type="note", source_id=1)
        db.add(item)
        db.commit()
        return item.id


# ------------------------------------------------------- builder and privacy
def test_lesson_contains_shareable_facts_only():
    built = build_lesson(LessonInputs(
        project_title="Partner API Launch", goal_text="Launch a partner API.", task_title="Write test plan",
        required_skills=["Testing/QA"], assignee_type="human",
        documents=[DeliveredDoc("Test plan: Write test plan", "test_plan", "# T\n## Scope\nx\n## Exit criteria\ny"),
                   DeliveredDoc("Completion note", "note", "Recorded by Elena Petrova on behalf of Mei Lin.\n\nDone.")],
        agent_feedback=["should be ignored for a person's task"],
        manager_lesson="Write load-test scenarios before the API is frozen."))
    c = built.content
    assert c.startswith("# Lesson: Write test plan") and DEMO_NOTICE in c
    assert "Partner API Launch" in c and "Testing/QA" in c and "a team member" in c
    assert "- Test plan: Write test plan (sections: Scope, Exit criteria)" in c
    assert "Write load-test scenarios before the API is frozen." in c
    assert "Elena" not in c and "Mei" not in c and "Completion note" not in c  # notes and names are not copied
    assert "should be ignored" not in c  # review feedback on a PERSON's work stays private
    assert takeaways(c) == ["Write load-test scenarios before the API is frozen.",
                            "Test plan: Write test plan (sections: Scope, Exit criteria)"]


def test_agent_feedback_is_included_because_agent_reviews_are_open():
    built = build_lesson(LessonInputs("P", "G", "Write test plan", ["Testing/QA"], "agent",
                                      agent_feedback=["Add performance and load scenarios"]))
    assert "## Feedback that improved the work\n- Add performance and load scenarios" in built.content
    assert "an AI agent" in built.content


def test_redaction_removes_secrets_and_contact_details():
    text_in = ("Use key sk-test-ABCDEFGHIJ123 and ghp_abcdefghij1234 or AKIAABCDEFGHIJKLMNOP. "
               "password: hunter2 api key = 12345abc. Mail ops.team@example.com or call +1 (555) 123-4567. "
               "Due 2026-12-04, sprint 12.")
    clean, n = redact(text_in)
    for secret in ("sk-test", "ghp_", "AKIA", "hunter2", "12345abc", "ops.team@example.com", "555"):
        assert secret not in clean, secret
    assert "2026-12-04" in clean and "sprint 12" in clean  # dates and short numbers are kept
    assert clean.count(REDACTED) == n == 7
    built = build_lesson(LessonInputs("P", "G", "T", [], "human", manager_lesson="Ask admin@corp.io for the token: abc"))
    assert "admin@corp.io" not in built.content and built.redactions == 2


# --------------------------------------------------- only accepted work
def test_accepting_work_creates_one_lesson_with_its_source(client, session_factory, approved):
    task_id = approved.tasks[REQUIREMENTS]
    to_review(client, task_id)
    assert search(client)["total"] == 0  # nothing until the work is accepted
    res = accept(client, task_id, lesson="Agree acceptance criteria with the partner before design starts.")
    assert res.status_code == 200
    with session_factory() as db:
        item = db.scalar(select(MemoryItem))
        project = db.get(Project, approved.id)
        audit_row = db.scalar(select(AuditLog).where(AuditLog.action == "memory.lesson_created"))
    assert (item.kind, item.source_type, item.source_id, item.project_id, item.org_id, item.archived) == (
        "lesson", "task", task_id, approved.id, project.org_id, False)
    assert item.created_at is not None
    assert audit_row.details["memory_id"] == item.id and audit_row.details["has_manager_lesson"] is True
    [hit] = search(client)["results"]
    assert (hit["task_id"], hit["project_id"], hit["project_title"]) == (task_id, approved.id, project.title)
    assert hit["takeaways"][0] == "Agree acceptance criteria with the partner before design starts."
    assert "Mei" not in hit["content"]


def test_unaccepted_work_never_creates_lessons(client, session_factory, approved):
    backend = approved.tasks[BACKEND]
    start(client, backend, headers=EMPLOYEE)
    submit(client, backend, headers=EMPLOYEE)
    review(client, backend, 2, "rework", "Add pagination")
    sent_back_with_lesson = client.post(f"/api/tasks/{backend}/review", headers=MANAGER,
                                        json={"rating": 2, "outcome": "rework", "comment": "x" * 5, "lesson": "nope"})
    assert sent_back_with_lesson.status_code == 422  # a lesson is refused unless the work is accepted
    assert count(session_factory, MemoryItem) == 0
    for title in (REQUIREMENTS, BACKEND):  # in review / in progress
        res = client.post(f"/api/tasks/{approved.tasks[title]}/lesson", headers=MANAGER)
        assert res.status_code == 409 and "accepted" in res.json()["detail"]
    assert count(session_factory, MemoryItem) == 0


def test_lesson_text_only_allowed_when_accepting(client, approved):
    task_id = approved.tasks[REQUIREMENTS]
    to_review(client, task_id)
    res = client.post(f"/api/tasks/{task_id}/review", headers=MANAGER,
                      json={"rating": 2, "outcome": "rework", "comment": "More detail", "lesson": "Something"})
    assert res.status_code == 422 and "only be recorded when the work is accepted" in res.json()["detail"]


def test_backfill_for_earlier_accepted_work_is_never_duplicated(client, session_factory):
    task_id = seeded_task_id(session_factory)
    first = client.post(f"/api/tasks/{task_id}/lesson", headers=MANAGER)
    assert first.status_code == 200
    again = client.post(f"/api/tasks/{task_id}/lesson", headers=MANAGER)
    assert again.json()["id"] == first.json()["id"] and count(session_factory, MemoryItem) == 1
    assert client.post(f"/api/tasks/{task_id}/lesson", headers=EMPLOYEE).status_code == 403
    assert client.post(f"/api/tasks/{task_id}/lesson").status_code == 401
    assert client.post(f"/api/tasks/{task_id}/lesson", headers=ORBIT).status_code == 404
    assert client.post("/api/tasks/999999/lesson", headers=MANAGER).status_code == 404


# ------------------------------------------------------------ duplicates
def test_database_rejects_a_second_lesson_for_the_same_task(client, session_factory):
    task_id = seeded_task_id(session_factory)
    client.post(f"/api/tasks/{task_id}/lesson", headers=MANAGER)
    with session_factory() as db:
        org = db.scalar(select(Task.org_id).where(Task.id == task_id))
        db.add(MemoryItem(org_id=org, kind="lesson", title="dup", content="dup", source_type="task", source_id=task_id))
        with pytest.raises(IntegrityError):
            db.flush()


def test_concurrent_requests_create_exactly_one_lesson(client, session_factory, monkeypatch):
    """Two requests pass the 'does a lesson exist?' check at the same time; the database lets only one insert win."""
    task_id = seeded_task_id(session_factory)
    ctx = ctx_for(session_factory)
    real_find = memory_service.find_lesson
    barrier = threading.Barrier(2)
    first_check = threading.local()

    def racing_find(db, org_id, tid):
        if not getattr(first_check, "done", False):  # each thread's first check: both see "no lesson yet"
            first_check.done = True
            barrier.wait(timeout=10)
            return None
        return real_find(db, org_id, tid)

    monkeypatch.setattr(memory_service, "find_lesson", racing_find)
    results, errors = [], []

    def worker():
        try:
            with session_factory() as db:
                task = db.get(Task, task_id)
                results.append(memory_service.ensure_lesson(db, ctx, task).id)
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(timeout=30)
    assert errors == [] and len(results) == 2 and results[0] == results[1]
    assert count(session_factory, MemoryItem) == 1
    assert count(session_factory, AuditLog, AuditLog.action == "memory.lesson_created") == 1  # the loser rolled back


def test_failure_while_saving_the_lesson_rolls_back_the_acceptance(client, session_factory, approved, monkeypatch):
    task_id = approved.tasks[REQUIREMENTS]
    to_review(client, task_id)

    def explode(*args, **kwargs):
        raise RuntimeError("simulated memory failure")

    monkeypatch.setattr(memory_service, "build_lesson", explode)
    with pytest.raises(RuntimeError, match="simulated memory failure"):
        accept(client, task_id)
    monkeypatch.undo()
    with session_factory() as db:
        assert db.get(Task, task_id).status == "review"
    assert count(session_factory, MemoryItem) == 0
    assert accept(client, task_id).status_code == 200 and count(session_factory, MemoryItem) == 1


# ------------------------------------------------------- search relevance
@pytest.fixture
def lessons(client, session_factory, approved):
    """Three accepted tasks: requirements (with a lesson text), backend, and the agent's test plan."""
    to_review(client, approved.tasks[REQUIREMENTS])
    accept(client, approved.tasks[REQUIREMENTS], lesson="Agree acceptance criteria with the partner first.")
    start(client, approved.tasks[BACKEND], headers=EMPLOYEE)
    submit(client, approved.tasks[BACKEND], headers=EMPLOYEE)
    accept(client, approved.tasks[BACKEND], lesson="Paginate every list endpoint from day one.")
    client.post(f"/api/tasks/{approved.tasks[TEST_PLAN]}/run-agent", headers=MANAGER)
    review(client, approved.tasks[TEST_PLAN], 2, "rework", "Add performance and load scenarios")
    client.post(f"/api/tasks/{approved.tasks[TEST_PLAN]}/run-agent", headers=MANAGER)
    accept(client, approved.tasks[TEST_PLAN])
    return approved


def test_search_ranks_the_most_relevant_lesson_first(client, lessons):
    # "partner" is in every lesson (the project goal); only the test-plan lesson has the other words.
    body = search(client, q="partner test plan load scenarios")
    assert body["query_terms"] == ["partner", "test", "plan", "load", "scenarios"]
    assert body["total"] == 3
    first = body["results"][0]
    assert first["title"] == f"Lesson: {TEST_PLAN}"
    assert set(first["matched_terms"]) == {"partner", "test", "plan", "load", "scenarios"}
    assert first["score"] > body["results"][1]["score"]  # clearly ahead of the lessons that only share "partner"
    assert body["results"][1]["matched_terms"] == ["partner"]
    assert "Add performance and load scenarios" in first["takeaways"]

    pagination = search(client, q="pagination paginate")["results"]
    assert pagination[0]["task_id"] == lessons.tasks[BACKEND]
    assert search(client, q="partner test plan load scenarios") == body  # deterministic


def test_title_matches_outrank_content_matches(client, session_factory):
    ctx = ctx_for(session_factory)
    with session_factory() as db:
        db.add_all([
            MemoryItem(org_id=ctx.org_id, kind="lesson", title="Lesson: Caching strategy", content="Use a CDN.",
                       source_type="note", source_id=1),
            MemoryItem(org_id=ctx.org_id, kind="lesson", title="Lesson: Deploy notes",
                       content="Remember caching headers.", source_type="note", source_id=2),
        ])
        db.commit()
    results = search(client, q="caching")["results"]
    assert [r["title"] for r in results] == ["Lesson: Caching strategy", "Lesson: Deploy notes"]
    assert results[0]["score"] == 3 and results[1]["score"] == 1


def test_filters_by_project_skill_kind_and_date(client, session_factory, lessons):
    assert search(client, project_id=lessons.id)["total"] == 3
    assert search(client, project_id=999999)["total"] == 0
    qa = search(client, skill="Testing/QA")["results"]
    assert [r["task_id"] for r in qa] == [lessons.tasks[TEST_PLAN]]
    assert search(client, kind="lesson")["total"] == 3 and search(client, kind="project_summary")["total"] == 0
    today = date.today()
    assert search(client, created_from=str(today - timedelta(days=1)), created_to=str(today + timedelta(days=1)))["total"] == 3
    assert search(client, created_from=str(today + timedelta(days=2)))["total"] == 0
    combined = search(client, q="endpoint", skill="Python")["results"]
    assert [r["task_id"] for r in combined] == [lessons.tasks[BACKEND]]


def test_missing_results_are_reported_plainly(client, session_factory, lessons):
    none = search(client, q="kubernetes helm")
    assert none["results"] == [] and none["message"] == 'No lessons match "kubernetes helm".'
    stop = search(client, q="the and for")
    assert stop["results"] == [] and "no searchable words" in stop["message"]
    assert query_terms("a an the to") == []
    assert search(client, skill="Machine Learning")["message"] == "No lessons match these filters yet."
    empty = KeywordMemorySearch().search
    with session_factory() as db:
        orbit = db.scalar(select(Organization.id).where(Organization.slug == ORBIT_SLUG))
        assert empty(db, orbit, "test plan", MemoryFilters()).hits == []  # an organization with no lessons


# ------------------------------------------------- isolation and permissions
def test_organizations_never_see_each_others_lessons(client, session_factory, lessons):
    orbit_lesson = add_orbit_lesson(session_factory)
    nova = search(client, q="ledger reconciliation")
    assert nova["results"] == []
    assert all(r["id"] != orbit_lesson for r in search(client)["results"])
    orbit_view = search(client, headers=ORBIT)
    assert [r["id"] for r in orbit_view["results"]] == [orbit_lesson]
    assert search(client, headers=ORBIT, q="test plan")["results"] == []
    nova_id = search(client)["results"][0]["id"]
    body = {"reason": "cross-org attempt"}
    assert client.post(f"/api/memory/{nova_id}/archive", headers=ORBIT, json=body).status_code == 404
    assert client.post(f"/api/memory/{orbit_lesson}/archive", headers=MANAGER, json=body).status_code == 404


def test_reading_is_for_everyone_in_the_org_but_changes_are_for_managers(client, lessons):
    assert search(client, headers=EMPLOYEE)["total"] == 3
    assert client.get("/api/memory").status_code == 401
    lesson_id = search(client)["results"][0]["id"]
    assert client.post(f"/api/memory/{lesson_id}/archive", headers=EMPLOYEE, json={"reason": "no"}).status_code == 403


def test_archived_lessons_are_hidden_from_search_and_agents_but_kept(client, session_factory, lessons):
    plan_lesson = next(r for r in search(client)["results"] if r["task_id"] == lessons.tasks[TEST_PLAN])
    assert client.post(f"/api/memory/{plan_lesson['id']}/archive", headers=MANAGER, json={}).status_code == 422
    res = client.post(f"/api/memory/{plan_lesson['id']}/archive", headers=MANAGER, json={"reason": "Outdated approach"})
    assert res.status_code == 200 and res.json()["archived"] is True
    assert client.post(f"/api/memory/{plan_lesson['id']}/archive", headers=MANAGER,
                       json={"reason": "again"}).status_code == 409
    assert search(client, q="load scenarios")["results"] == []
    assert search(client, headers=EMPLOYEE, include_archived="true")["total"] == 2  # employees never see archived
    assert search(client, include_archived="true")["total"] == 3
    with session_factory() as db:
        tc_ctx = ctx_for(session_factory)
        assert KeywordMemorySearch().search(db, tc_ctx.org_id, "load scenarios", MemoryFilters()).hits == []
    restored = client.post(f"/api/memory/{plan_lesson['id']}/restore", headers=MANAGER, json={"reason": "Still valid"})
    assert restored.json()["archived"] is False and search(client, q="load scenarios")["total"] == 1
    assert count(session_factory, AuditLog, AuditLog.action.in_(["memory.lesson_archived", "memory.lesson_restored"])) == 2


# ----------------------------------------------- agents learn from memory
def test_agent_uses_lessons_from_earlier_accepted_work(client, session_factory, lessons):
    second = approve_project(client, session_factory, {
        TEST_PLAN: ("agent", lookup(session_factory, AIAgent, "QA Planner Agent"))})
    run = client.post(f"/api/tasks/{second.tasks[TEST_PLAN]}/run-agent", headers=MANAGER).json()
    memory_step = next(s for s in run["steps"] if s["tool"] == "search_memory")
    assert memory_step["status"] == "ok"
    detail = client.get(f"/api/projects/{second.id}", headers=MANAGER).json()
    document = next(t for t in detail["tasks"] if t["title"] == TEST_PLAN)["artifacts"][0]["content"]
    section = document.split("## Lessons from organizational memory", 1)[1]
    assert f"**Lesson: {TEST_PLAN}**" in section and "Add performance and load scenarios" in section
    assert "(from 'Write test plan and test cases' in" in section


def test_agent_memory_search_is_scoped_to_its_organization(client, session_factory, approved):
    add_orbit_lesson(session_factory, title="Lesson: Write test plan and test cases",
                     content="Orbit-only secret practice for test plans.")
    run = client.post(f"/api/tasks/{approved.tasks[TEST_PLAN]}/run-agent", headers=MANAGER).json()
    assert run["status"] == "succeeded"
    detail = client.get(f"/api/projects/{approved.id}", headers=MANAGER).json()
    document = next(t for t in detail["tasks"] if t["title"] == TEST_PLAN)["artifacts"][0]["content"]
    assert "Orbit-only" not in document and "Lessons from organizational memory" not in document


def test_project_page_links_tasks_to_their_lessons(client, lessons):
    detail = client.get(f"/api/projects/{lessons.id}", headers=EMPLOYEE).json()
    by_title = {t["title"]: t for t in detail["tasks"]}
    assert by_title[REQUIREMENTS]["lesson_id"] is not None and by_title[BACKEND]["lesson_id"] is not None
    assert by_title["Design user interface"]["lesson_id"] is None


def test_remember_stage_fills_in_missing_lessons(client, session_factory):
    from app.ai.pipeline import PipelineState, ProjectPipeline
    from app.ai.service import get_ai_service

    with session_factory() as db:
        seeded = db.scalar(select(Task).where(Task.title == CHANGELOG))
        ProjectPipeline(db, ctx_for(session_factory), get_ai_service()).remember(
            PipelineState(project_id=seeded.project_id, stage="execute"))
    assert count(session_factory, MemoryItem) == 1


# --------------------------------------------------------------- migration
def test_memory_migration_upgrades_downgrades_and_keeps_data(db_url):
    cfg = alembic_config(db_url)
    command.upgrade(cfg, "f0a4e7665e0b")
    engine = make_engine(db_url)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO organizations (name, industry_package, created_at) VALUES ('O', 'x', CURRENT_TIMESTAMP)"))
        conn.execute(text("INSERT INTO memory_items (org_id, kind, title, content, source_type, source_id, created_at) "
                          "VALUES (1, 'lesson', 'Kept', 'Body', 'task', 7, CURRENT_TIMESTAMP)"))
    command.upgrade(cfg, "head")
    columns = {c["name"] for c in inspect(engine).get_columns("memory_items")}
    assert {"project_id", "archived"} <= columns
    indexes = {i["name"]: i for i in inspect(engine).get_indexes("memory_items")}
    assert indexes["uq_memory_items_org_source"]["unique"]
    with engine.connect() as conn:
        assert conn.execute(text("SELECT title, archived, project_id FROM memory_items")).one() == ("Kept", 0, None)

    command.downgrade(cfg, "f0a4e7665e0b")
    engine.dispose()
    engine = make_engine(db_url)
    assert {"project_id", "archived"}.isdisjoint({c["name"] for c in inspect(engine).get_columns("memory_items")})
    with engine.connect() as conn:
        assert conn.execute(text("SELECT title FROM memory_items")).scalar_one() == "Kept"  # rows survive the rollback
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "f0a4e7665e0b"
    command.upgrade(cfg, "head")  # and it can be applied again
    engine.dispose()


def test_migration_refuses_to_run_over_duplicate_rows(db_url):
    cfg = alembic_config(db_url)
    command.upgrade(cfg, "f0a4e7665e0b")
    engine = make_engine(db_url)
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO organizations (name, industry_package, created_at) VALUES ('O', 'x', CURRENT_TIMESTAMP)"))
        for _ in range(2):
            conn.execute(text("INSERT INTO memory_items (org_id, kind, title, content, source_type, source_id, created_at) "
                              "VALUES (1, 'lesson', 'Dup', 'Body', 'task', 7, CURRENT_TIMESTAMP)"))
    with pytest.raises(RuntimeError, match="duplicate memory rows"):
        command.upgrade(cfg, "head")
    with engine.connect() as conn:
        assert conn.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == "f0a4e7665e0b"
        assert conn.execute(text("SELECT COUNT(*) FROM memory_items")).scalar_one() == 2  # nothing was changed
    engine.dispose()
