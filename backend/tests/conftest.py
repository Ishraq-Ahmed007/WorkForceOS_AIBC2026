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
