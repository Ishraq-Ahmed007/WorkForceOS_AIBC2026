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


MANAGER = {"X-Demo-User": "manager"}
EMPLOYEE = {"X-Demo-User": "employee"}
ORBIT = {"X-Demo-User": "orbit-manager"}


@pytest.fixture
def client(session_factory):
    """API test client backed by a seeded temporary database."""
    import warnings

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        from fastapi.testclient import TestClient

    from app.deps import get_db
    from app.main import app
    from app.seed import seed_missing_demo_orgs

    with session_factory() as db:
        seed_missing_demo_orgs(db)

    def _override_db():
        db = session_factory()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _override_db
    yield TestClient(app)
    app.dependency_overrides.clear()
