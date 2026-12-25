"""Seed, reset safety, database-path and migration tests (temporary databases only)."""
import json
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest
from alembic import command
from sqlalchemy import func, select, text

from app.config import BACKEND_DIR, Settings, resolve_sqlite_url
from app.db import make_engine
from app.modules.audit.models import AuditLog
from app.modules.employees.models import Employee
from app.modules.memory.models import MemoryItem
from app.modules.orgs.models import Department, Organization
from app.modules.projects.models import Project
from app.modules.tasks.models import Task
from app.seed import NOVA_SLUG, ORBIT_SLUG, ResetRefused, main, reset_demo_orgs, seed_missing_demo_orgs
from tests.conftest import alembic_config

REPO_ROOT = BACKEND_DIR.parent
EXPECTED_DB = f"sqlite:///{(BACKEND_DIR / 'agentaxis.db').as_posix()}"


def table_counts(session_factory) -> dict[str, int]:
    """Row count of EVERY table in the database file, including alembic_version."""
    with session_factory() as db:
        names = db.execute(text("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")).scalars()
        return {n: db.execute(text(f'SELECT COUNT(*) FROM "{n}"')).scalar_one() for n in names}


def org_by_slug(db, slug):
    return db.scalar(select(Organization).where(Organization.slug == slug))


def count(db, model, org_id):
    return db.scalar(select(func.count()).select_from(model).where(model.org_id == org_id))


# ------------------------------------------------------------ database path
def test_relative_sqlite_path_is_anchored_to_backend(tmp_path, monkeypatch):
    for cwd in (tmp_path, REPO_ROOT, BACKEND_DIR):
        monkeypatch.chdir(cwd)
        assert resolve_sqlite_url("sqlite:///./agentaxis.db") == EXPECTED_DB
        assert Settings(database_url="sqlite:///./agentaxis.db").database_url == EXPECTED_DB


def test_non_relative_urls_unchanged():
    assert resolve_sqlite_url("sqlite:///:memory:") == "sqlite:///:memory:"
    absolute = f"sqlite:///{(REPO_ROOT / 'x.db').as_posix()}"
    assert resolve_sqlite_url(absolute) == absolute
    assert resolve_sqlite_url("postgresql://u@h/db") == "postgresql://u@h/db"


def test_settings_resolve_same_db_from_repo_root():
    """A fresh process started in the repo root resolves backend/agentaxis.db."""
    env = {**os.environ, "PYTHONPATH": str(BACKEND_DIR)}
    env.pop("DATABASE_URL", None)
    out = subprocess.run(
        [sys.executable, "-c", "from app.config import get_settings; print(get_settings().database_url)"],
        cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True,
    )
    assert out.stdout.strip() == EXPECTED_DB


def test_alembic_from_repo_root_creates_no_stray_db(tmp_path):
    db_file = tmp_path / "root-run.db"
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{db_file.as_posix()}"}
    before = set(REPO_ROOT.glob("*.db"))
    subprocess.run([sys.executable, "-m", "alembic", "-c", "backend/alembic.ini", "upgrade", "head"],
                   cwd=REPO_ROOT, env=env, capture_output=True, text=True, check=True)
    assert db_file.exists()
    assert set(REPO_ROOT.glob("*.db")) == before


# --------------------------------------------------------------- migrations
def test_migrations_match_models(db_url, session_factory):
    command.check(alembic_config(db_url))  # raises if models and migrations differ


def test_slug_backfill_for_previously_seeded_db(db_url):
    cfg = alembic_config(db_url)
    command.upgrade(cfg, "c07519022769")
    engine = make_engine(db_url)
    with engine.begin() as conn:
        for name in ("Nova Software Inc.", "Orbit Fintech Ltd.", "Someone Else Ltd."):
            conn.execute(text("INSERT INTO organizations (name, industry_package, created_at) "
                              "VALUES (:n, 'x', CURRENT_TIMESTAMP)"), {"n": name})
    command.upgrade(cfg, "head")
    with engine.connect() as conn:
        slugs = dict(conn.execute(text("SELECT name, slug FROM organizations")).all())
    engine.dispose()
    assert slugs == {"Nova Software Inc.": NOVA_SLUG, "Orbit Fintech Ltd.": ORBIT_SLUG, "Someone Else Ltd.": None}


def test_migration_removes_remaining_agent_traces(db_url):
    """6636efff6c52 deletes what AI agents left behind and keeps everything people did."""
    cfg = alembic_config(db_url)
    command.upgrade(cfg, "2a88c9ab2354")
    engine = make_engine(db_url)
    now = "CURRENT_TIMESTAMP"
    with engine.begin() as conn:
        for sql in (
            f"INSERT INTO organizations (id, name, industry_package, created_at) VALUES (1, 'Org', 'x', {now})",
            f"INSERT INTO projects (id, org_id, title, status, created_at) VALUES (1, 1, 'P', 'active', {now})",
            "INSERT INTO tasks (id, org_id, project_id, title, description, required_skills, estimated_hours, priority,"
            f" status, rework_count, assignee_type, assignee_id, created_at)"
            f" VALUES (1, 1, 1, 'T', '', '[]', 4, 'medium', 'review', 0, 'human', 7, {now})",
            "INSERT INTO assignment_proposals (org_id, task_id, candidate_type, candidate_id, rank, score,"
            f" score_breakdown, explanation, status, created_at) VALUES (1, 1, 'human', 7, 1, 0.9, '{{}}', '', 'approved', {now})",
        ):
            conn.execute(text(sql))
        for who, content in (("human", "A person's note"), ("agent", "An AI agent's spec")):
            conn.execute(text("INSERT INTO task_artifacts (org_id, task_id, produced_by_type, produced_by_id, kind, content,"
                              f" created_at) VALUES (1, 1, :who, 7, 'doc', :content, {now})"), {"who": who, "content": content})
        for actor, action, details in (
            ("user", "project.created", "{}"),
            ("agent", "agent.run_finished", "{}"),
            ("user", "agent.run_started", "{}"),
            ("user", "task.assigned", '{"assignee_type": "agent", "assignee_id": 2}'),
            ("user", "task.assigned", '{"assignee_type": "human", "assignee_id": 7}'),
        ):
            conn.execute(text("INSERT INTO audit_logs (org_id, actor_type, action, entity_type, details, created_at)"
                              f" VALUES (1, :actor, :action, 'task', :details, {now})"),
                         {"actor": actor, "action": action, "details": details})
        for title, done_by in (("From an agent", "an AI agent"), ("From a person", "a team member")):
            conn.execute(text(f"INSERT INTO memory_items (org_id, kind, title, content, created_at) VALUES"
                              f" (1, 'lesson', :title, :content, {now})"),
                         {"title": title, "content": f"# T\n- **Done by:** {done_by} (accepted by a manager)"})

    def rows(sql):
        with engine.connect() as conn:
            return conn.execute(text(sql)).all()

    def columns(table):
        return {r[1] for r in rows(f"PRAGMA table_info({table})")}

    command.upgrade(cfg, "head")
    assert rows("SELECT content FROM task_artifacts") == [("A person's note",)]
    assert [(a, json.loads(d)) for a, d in rows("SELECT action, details FROM audit_logs ORDER BY id")] == [
        ("project.created", {}), ("task.assigned", {"assignee_type": "human", "assignee_id": 7})]
    assert rows("SELECT title FROM memory_items") == [("From a person",)]
    assert rows("SELECT assignee_id, status FROM tasks") == [(7, "review")]
    assert rows("SELECT candidate_id, status FROM assignment_proposals") == [(7, "approved")]
    assert "assignee_type" not in columns("tasks")
    assert "candidate_type" not in columns("assignment_proposals")
    assert "produced_by_type" not in columns("task_artifacts")

    command.downgrade(cfg, "2a88c9ab2354")  # columns come back, every row marked as a person's
    assert rows("SELECT assignee_type FROM tasks") == [("human",)]
    assert rows("SELECT candidate_type FROM assignment_proposals") == [("human",)]
    assert rows("SELECT produced_by_type FROM task_artifacts") == [("human",)]
    command.upgrade(cfg, "head")
    engine.dispose()


# ------------------------------------------------------------------ seeding
def test_seed_creates_expected_demo_data(session_factory):
    with session_factory() as db:
        assert sorted(seed_missing_demo_orgs(db)) == [
            "Nova Software Inc.", "Orbit Fintech Ltd.", "Padma Creative Studio"]
        nova, orbit = org_by_slug(db, NOVA_SLUG), org_by_slug(db, ORBIT_SLUG)
        assert (count(db, Department, nova.id), count(db, Employee, nova.id)) == (4, 15)
        assert count(db, Employee, orbit.id) == 2


def test_seed_twice_creates_no_duplicates(session_factory):
    assert main([], session_factory) == 0
    first = table_counts(session_factory)
    assert main([], session_factory) == 0
    assert table_counts(session_factory) == first


# -------------------------------------------------------------------- reset
def test_reset_without_yes_changes_nothing(session_factory, capsys):
    main([], session_factory)
    before = table_counts(session_factory)
    assert main(["--reset"], session_factory) == 0
    assert table_counts(session_factory) == before
    out = capsys.readouterr().out
    assert "DRY RUN" in out and "Nothing was changed" in out and "Nova Software Inc." in out


def test_yes_without_reset_changes_nothing(session_factory):
    main([], session_factory)
    before = table_counts(session_factory)
    assert main(["--yes"], session_factory) == 2
    assert table_counts(session_factory) == before


def _add_third_org(db) -> int:
    org = Organization(slug="acme-hospital", name="Acme Hospital", industry_package="hospital")
    db.add(org)
    db.flush()
    dept = Department(org_id=org.id, name="Cardiology")
    db.add(dept)
    db.flush()
    db.add(Employee(org_id=org.id, department_id=dept.id, name="Dr. Third Org", title="Cardiologist"))
    project = Project(org_id=org.id, title="Ward rota", description="Plan the ward rota")
    db.add(project)
    db.flush()
    db.add(Task(org_id=org.id, project_id=project.id, title="Draft rota"))
    db.add(MemoryItem(org_id=org.id, kind="lesson", title="Third org lesson", content="Keep me"))
    db.add(AuditLog(org_id=org.id, actor_type="system", action="test.created", entity_type="organization"))
    db.commit()
    return org.id


def test_reset_with_yes_resets_demo_orgs_and_preserves_others(session_factory):
    main([], session_factory)
    with session_factory() as db:
        third_id = _add_third_org(db)
        nova = org_by_slug(db, NOVA_SLUG)
        # simulate data created while testing the demo
        db.add(Project(org_id=nova.id, title="Temporary test project", description="tmp"))
        db.add(MemoryItem(org_id=nova.id, kind="lesson", title="Temporary lesson", content="tmp"))
        db.commit()
        third_before = {m.__name__: count(db, m, third_id)
                        for m in (Department, Employee, Project, Task, MemoryItem, AuditLog)}
        alembic_before = db.execute(text("SELECT version_num FROM alembic_version")).scalar_one()
    tables_before = set(table_counts(session_factory))

    assert main(["--reset", "--yes"], session_factory) == 0

    with session_factory() as db:
        nova, orbit = org_by_slug(db, NOVA_SLUG), org_by_slug(db, ORBIT_SLUG)
        # demo orgs re-seeded cleanly, test-created records gone
        assert count(db, Employee, nova.id) == 15
        assert count(db, Employee, orbit.id) == 2
        assert db.scalar(select(Project).where(Project.title == "Temporary test project")) is None
        assert db.scalar(select(MemoryItem).where(MemoryItem.title == "Temporary lesson")) is None
        assert db.scalar(select(func.count()).select_from(Organization)) == 4
        # third org untouched
        assert db.get(Organization, third_id).name == "Acme Hospital"
        assert {m.__name__: count(db, m, third_id)
                for m in (Department, Employee, Project, Task, MemoryItem, AuditLog)} == third_before
        # schema and migration history preserved
        assert db.execute(text("SELECT version_num FROM alembic_version")).scalar_one() == alembic_before
    assert set(table_counts(session_factory)) == tables_before


def test_reset_refuses_non_sqlite():
    fake_db = SimpleNamespace(get_bind=lambda: SimpleNamespace(dialect=SimpleNamespace(name="postgresql")))
    with pytest.raises(ResetRefused):
        reset_demo_orgs(fake_db)
