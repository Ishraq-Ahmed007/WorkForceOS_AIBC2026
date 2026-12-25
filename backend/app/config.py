"""Application settings, loaded from environment variables / backend/.env.

Relative SQLite paths are resolved against the backend folder (not the
terminal's current directory), so the API, Alembic and the seed script
always use the same database file wherever they are run from.
"""
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlsplit

from pydantic import SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
SQLITE_PREFIX = "sqlite:///"
DAY_NAMES = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")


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

    # The AgentAxis product database (relative paths resolve to backend/).
    database_url: str = "sqlite:///./agentaxis.db"

    # "demo" = the built-in rules (no language model). "ollama" = a free language model on this
    # computer. "gemini" = Google's free plan: online, so messages leave this computer.
    # The rules are always the backup. Nothing that costs money is used.
    llm_provider: str = "demo"
    ollama_url: str = "http://127.0.0.1:11434"  # this computer only: client messages never leave it
    ollama_model: str = "qwen3:4b-instruct"  # not qwen3:4b, which "thinks" first and is much slower
    ollama_timeout_seconds: float = 60
    gemini_api_key: SecretStr = SecretStr("")  # only in backend/.env, never in the code or the browser
    gemini_model: str = "gemini-3.5-flash-lite"
    gemini_timeout_seconds: float = 20

    # How long a proposed card waits for a person's decision. The worker expires due cards.
    card_expiry_hours: int = 24
    # How long a handover offer waits for a backup (used by the later handover feature).
    handover_timeout_working_hours: int = 4
    # Monthly AI actions per plan. Counted by UsageCounter; exhaustion falls back to rules.
    ai_allowance_free: int = 50
    ai_allowance_pro: int = 2000
    ai_allowance_business: int = 10000

    # Days nobody works, comma-separated. Used when PromiseDesk works out a realistic date.
    # Many Bangladeshi offices would set this to "friday,saturday".
    weekend_days: str = "saturday,sunday"

    # PromiseDesk's first connector. It stays off until the owner supplies an
    # app password and turns it on; no mailbox is read by default.
    imap_enabled: bool = False
    imap_host: str = "imap.gmail.com"
    imap_port: int = 993
    imap_username: str = ""
    imap_password: str = ""
    imap_mailbox: str = "INBOX"
    imap_lookback_days: int = 7
    imap_limit: int = 50

    # Where the web app runs. Comma-separated if there are several.
    frontend_origin: str = "http://localhost:3000"
    # Send the login cookie over HTTPS only. Turn on (true) whenever the app is served over HTTPS.
    cookie_secure: bool = False

    @property
    def allowed_origins(self) -> list[str]:
        return [o.strip().rstrip("/") for o in self.frontend_origin.split(",") if o.strip()]

    @property
    def weekend_numbers(self) -> frozenset[int]:
        """Weekend days as numbers (Monday = 0)."""
        return frozenset(DAY_NAMES.index(d.strip().lower()) for d in self.weekend_days.split(",") if d.strip())

    @field_validator("weekend_days")
    @classmethod
    def _known_days(cls, v: str) -> str:
        days = {d.strip().lower() for d in v.split(",") if d.strip()}
        if days - set(DAY_NAMES) or len(days) > 6:
            raise ValueError("WEEKEND_DAYS must be day names such as friday,saturday, leaving at least one working day")
        return v

    @field_validator("gemini_api_key", mode="before")
    @classmethod
    def _no_stray_spaces(cls, v):  # easily pasted along with the key
        return v.strip() if isinstance(v, str) else v

    @field_validator("ollama_url")
    @classmethod
    def _this_computer_only(cls, v: str) -> str:
        if urlsplit(v).hostname not in ("127.0.0.1", "localhost", "::1"):
            raise ValueError("OLLAMA_URL must be on this computer (127.0.0.1 or localhost)")
        return v

    @field_validator("database_url")
    @classmethod
    def _anchor_sqlite_path(cls, v: str) -> str:
        return resolve_sqlite_url(v)


@lru_cache
def get_settings() -> Settings:
    return Settings()
