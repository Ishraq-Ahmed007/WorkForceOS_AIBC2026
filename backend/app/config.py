"""Application settings, loaded from environment variables / backend/.env.

Relative SQLite paths are resolved against the backend folder (not the
terminal's current directory), so the API, Alembic and the seed script
always use the same database file wherever they are run from.
"""
from functools import lru_cache
from pathlib import Path

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
SQLITE_PREFIX = "sqlite:///"


def resolve_sqlite_url(url: str) -> str:
    """'sqlite:///./x.db' -> 'sqlite:///<backend>/x.db'. Other URLs are returned unchanged."""
    if not url.startswith(SQLITE_PREFIX):
        return url
    path = url[len(SQLITE_PREFIX):]
    if path in ("", ":memory:") or Path(path).is_absolute():
        return url
    return SQLITE_PREFIX + (BACKEND_DIR / path).resolve().as_posix()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=BACKEND_DIR / ".env", extra="ignore")

    # A NEW database file for the AgentAxis product. The old demo databases
    # (workforceos*.db) are left untouched.
    database_url: str = "sqlite:///./agentaxis.db"

    # demo | anthropic | openai_compat  (see app/ai/service.py for how this is resolved)
    llm_provider: str = "demo"
    # SecretStr hides the value in logs, reprs and error messages.
    anthropic_api_key: SecretStr = SecretStr("")
    anthropic_model: str = "claude-sonnet-5-5"
    openai_compat_base_url: str = ""
    openai_compat_api_key: SecretStr = SecretStr("")
    openai_compat_model: str = ""

    # Where the web app runs. Comma-separated if there are several.
    frontend_origin: str = "http://localhost:3000"
    # Send the login cookie over HTTPS only. Turn on (true) whenever the app is served over HTTPS.
    cookie_secure: bool = False

    @property
    def allowed_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.frontend_origin.split(",") if o.strip()]

    @field_validator("database_url")
    @classmethod
    def _anchor_sqlite_path(cls, v: str) -> str:
        return resolve_sqlite_url(v)


@lru_cache
def get_settings() -> Settings:
    return Settings()
