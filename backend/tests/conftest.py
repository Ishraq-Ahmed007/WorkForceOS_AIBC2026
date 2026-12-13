"""Test setup.

SAFETY: before any app module is imported, DATABASE_URL is pointed at a
throwaway file, so no test can ever touch backend/workforceos.db.
Each test gets its own fresh SQLite database built by running the real
Alembic migrations.
"""
import os
import tempfile
from pathlib import Path

_SAFETY_DIR = Path(tempfile.mkdtemp(prefix="workforceos-tests-"))
os.environ["DATABASE_URL"] = f"sqlite:///{(_SAFETY_DIR / 'never-used.db').as_posix()}"
os.environ["LLM_PROVIDER"] = "demo"

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy.orm import sessionmaker  # noqa: E402

from app.config import BACKEND_DIR  # noqa: E402
from app.db import make_engine  # noqa: E402


LOOPBACK = {"127.0.0.1", "::1", "localhost"}


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Applies to EVERY test: connecting to a non-local address fails the test.

    Loopback stays allowed: on Windows the in-process test client uses a
    127.0.0.1 socket pair internally. Nothing can reach an external API.
    (Subprocess-based tests run in their own processes and make no network calls.)
    """
    import socket

    real_connect, real_create = socket.socket.connect, socket.create_connection

    def host_of(address):
        return address[0] if isinstance(address, tuple) else address

    def guarded_connect(sock, address, *args, **kwargs):
        if host_of(address) not in LOOPBACK:
            raise AssertionError(f"Network access attempted during tests: {address!r}")
        return real_connect(sock, address, *args, **kwargs)

    def guarded_create(address, *args, **kwargs):
        if host_of(address) not in LOOPBACK:
            raise AssertionError(f"Network access attempted during tests: {address!r}")
        return real_create(address, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket, "create_connection", guarded_create)


def alembic_config(db_url: str) -> Config:
    cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    cfg.attributes["database_url"] = db_url
    return cfg


@pytest.fixture
def db_url(tmp_path: Path) -> str:
    return f"sqlite:///{(tmp_path / 'test.db').as_posix()}"


@pytest.fixture
def session_factory(db_url: str):
    """A fresh, fully migrated temporary database."""
    command.upgrade(alembic_config(db_url), "head")
    engine = make_engine(db_url)
    yield sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)
    engine.dispose()


# Logged-in sample members (sessions are created by create_test_sessions for every `client`).
#   MANAGER  = Elena Petrova, owner of Nova Software Inc. (every permission)
#   EMPLOYEE = Aisha Okonkwo, member of Nova (default "Member" role: no extra permissions)
#   ORBIT    = the owner of Orbit Fintech Ltd., a second workspace (isolation tests)
TEST_TOKENS = {
    "elena@nova-software.example": "test-token-elena",
    "aisha@nova-software.example": "test-token-aisha",
    "orbit@orbit-fintech.example": "test-token-orbit",
}
MANAGER = {"Authorization": "Bearer test-token-elena"}
EMPLOYEE = {"Authorization": "Bearer test-token-aisha"}
ORBIT = {"Authorization": "Bearer test-token-orbit"}
NOBODY = {"Authorization": "Bearer not-a-real-token"}


def create_test_sessions(db) -> None:
    """A session (fixed token, active workspace chosen) for each sample account."""
    from sqlalchemy import select

    from app.modules.identity.models import Account
    from app.modules.identity.service import create_session
    from app.modules.orgs.models import User

    for email, token in TEST_TOKENS.items():
        account = db.scalar(select(Account).where(Account.email == email))
        org_id = db.scalar(select(User.org_id).where(User.account_id == account.id))
        create_session(db, account, active_org_id=org_id, token=token)
    db.commit()


@pytest.fixture
def client(session_factory):
    """API test client backed by a seeded temporary database."""
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from fastapi.testclient import TestClient

    from app.deps import get_db
    from app.main import app
    from app.modules.identity.service import login_limiter, join_limiter
    from app.seed import seed_missing_demo_orgs

    with session_factory() as db:
        seed_missing_demo_orgs(db)
        create_test_sessions(db)
    login_limiter.reset()
    join_limiter.reset()

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    yield TestClient(app)
    app.dependency_overrides.clear()


HANDLES = {"manager": "elena@nova-software.example", "employee": "aisha@nova-software.example",
           "orbit-manager": "orbit@orbit-fintech.example"}


def member_of(db, who: str = "manager"):
    """The workspace member (users row) of a sample account: 'manager', 'employee' or 'orbit-manager'."""
    from sqlalchemy import select

    from app.modules.identity.models import Account
    from app.modules.orgs.models import User

    return db.scalar(select(User).join(Account, Account.id == User.account_id).where(Account.email == HANDLES[who]))


def ctx_of(db, who: str = "manager"):
    """The RequestContext the API would build for this sample member."""
    from app.deps import context_for

    return context_for(db, member_of(db, who))


# ------------------------------------------------------------ sample project
# A project is created empty; tasks are added by hand; then people are suggested.
SAMPLE_DESCRIPTION = "Build a customer feedback portal with login and analytics by Friday."
SAMPLE_TASKS = [
    {"title": "Clarify requirements and acceptance criteria", "required_skills": ["Product Management", "Technical Writing"],
     "estimated_hours": 6, "priority": "high", "description": "Turn the goal into user stories with clear acceptance criteria."},
    {"title": "Design REST API and data model", "required_skills": ["API Design", "PostgreSQL"],
     "estimated_hours": 8, "priority": "high", "description": "Define endpoints, request/response schemas and database tables."},
    {"title": "Implement backend services", "required_skills": ["Python", "FastAPI"],
     "estimated_hours": 16, "priority": "high", "description": "Build the API endpoints and business logic."},
    {"title": "Implement user authentication", "required_skills": ["Security", "Python"],
     "estimated_hours": 10, "priority": "high", "description": "Secure sign-up/login, sessions and role checks."},
    {"title": "Design user interface", "required_skills": ["UI/UX Design"],
     "estimated_hours": 8, "priority": "medium", "description": "Wireframes and visual design for the main screens."},
    {"title": "Build frontend screens", "required_skills": ["React", "TypeScript"],
     "estimated_hours": 16, "priority": "medium", "description": "Implement the screens and connect them to the API."},
    {"title": "Build analytics and reporting", "required_skills": ["Data Analysis", "Python"],
     "estimated_hours": 10, "priority": "medium", "description": "Aggregate usage data and expose charts/reports."},
    {"title": "Write test plan and test cases", "required_skills": ["Testing/QA", "Test Automation"],
     "estimated_hours": 6, "priority": "medium", "description": "Define test scenarios covering the acceptance criteria."},
    {"title": "Write user and API documentation", "required_skills": ["Technical Writing"],
     "estimated_hours": 4, "priority": "low", "description": "User guide and API reference for the delivered features."},
]


def create_sample_project(client, headers=None, title="Customer Feedback Portal", tasks=None, suggest=True) -> dict:
    """Create a project with the sample tasks through the API, then ask for suggestions. Returns the detail."""
    headers = headers or MANAGER
    res = client.post("/api/projects", headers=headers, json={"title": title, "description": SAMPLE_DESCRIPTION})
    assert res.status_code == 201, res.text
    project_id = res.json()["id"]
    for task in SAMPLE_TASKS if tasks is None else tasks:
        res = client.post(f"/api/projects/{project_id}/tasks", headers=headers, json=task)
        assert res.status_code == 201, res.text
    if suggest:
        res = client.post(f"/api/projects/{project_id}/allocate", headers=headers)
        assert res.status_code == 200, res.text
    return client.get(f"/api/projects/{project_id}", headers=headers).json()


def assign_top_suggestions(client, project_id: int, headers=None) -> dict[str, int]:
    """Give every unassigned task to its top suggestion. Returns {task title: employee id}."""
    headers = headers or MANAGER
    body = client.get(f"/api/projects/{project_id}/proposals", headers=headers).json()
    chosen = {}
    for t in body["tasks"]:
        if t["assignee_id"] is None and t["proposals"]:
            top = t["proposals"][0]
            res = client.post(f"/api/tasks/{t['task_id']}/assign", headers=headers,
                              json={"employee_id": top["candidate_id"]})
            assert res.status_code == 200, res.text
            chosen[t["title"]] = top["candidate_id"]
    return chosen
