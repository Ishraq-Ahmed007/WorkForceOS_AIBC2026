"""Provider selection + safe generation.

`resolve_provider(settings)` decides which provider is active and explains
why. In this phase real LLM providers are never activated: the result is
always the Demo provider, with a human-readable reason.

`AIService.generate(request, schema)`:
  1. asks the active provider for JSON,
  2. validates it against the Pydantic `schema`,
  3. on failure retries once (real providers only; Demo is deterministic),
  4. then falls back to the Demo provider and records `fallback_reason`,
  5. raises AIUnavailable if nothing produces valid output.
It never returns unvalidated data.
"""
import logging
from dataclasses import asdict, dataclass
from typing import Generic, Literal, Optional, TypeVar

from pydantic import BaseModel, ValidationError

from app.ai.providers.base import AIRequest, LLMProvider, ProviderError
from app.ai.providers.demo import DemoProvider
from app.ai.providers.llm import NOT_ENABLED, AnthropicProvider, OpenAICompatProvider
from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

# Real (paid, networked) providers stay off until the project owner explicitly
# approves a live integration milestone.
LIVE_PROVIDERS_ENABLED = False

KNOWN_PROVIDERS = ("demo", "anthropic", "openai_compat")


class AIUnavailable(RuntimeError):
    """No provider could produce valid output."""


@dataclass(frozen=True)
class AIStatus:
    configured_provider: str  # what LLM_PROVIDER says
    active_provider: str  # what is actually used
    mode: Literal["demo", "llm"]
    reason: Optional[str]  # why demo mode is active (None when a real LLM is active)

    def public_dict(self) -> dict:
        """Safe to send to the browser: never contains keys or URLs."""
        return asdict(self)


def resolve_provider(settings: Settings) -> tuple[LLMProvider, AIStatus]:
    configured = settings.llm_provider.strip().lower()

    def demo(reason: str) -> tuple[LLMProvider, AIStatus]:
        return DemoProvider(), AIStatus(configured, "demo", "demo", reason)

    if configured == "demo":
        return demo("LLM_PROVIDER is set to 'demo'")
    if configured not in KNOWN_PROVIDERS:
        return demo(f"unknown LLM_PROVIDER {configured!r}")

    if configured == "anthropic":
        if not settings.anthropic_api_key.get_secret_value():
            return demo("ANTHROPIC_API_KEY is not set")
        provider: LLMProvider = AnthropicProvider()
    else:  # openai_compat
        missing = [name for name, value in (
            ("OPENAI_COMPAT_BASE_URL", settings.openai_compat_base_url),
            ("OPENAI_COMPAT_API_KEY", settings.openai_compat_api_key.get_secret_value()),
            ("OPENAI_COMPAT_MODEL", settings.openai_compat_model),
        ) if not value]
        if missing:
            return demo(f"{', '.join(missing)} not set")
        provider = OpenAICompatProvider()

    if not LIVE_PROVIDERS_ENABLED:
        return demo(NOT_ENABLED)
    return provider, AIStatus(configured, provider.name, "llm", None)


@dataclass
class AIResult(Generic[T]):
    data: T
    provider: str  # provider that produced `data`
    mode: Literal["demo", "llm"]
    attempts: int  # total provider calls made
    fallback_reason: Optional[str] = None


class AIService:
    def __init__(self, primary: LLMProvider, status: AIStatus, fallback: Optional[LLMProvider] = None):
        self.primary = primary
        self.status = status
        self.fallback = fallback if fallback is not None else DemoProvider()

    def _try(self, provider: LLMProvider, request: AIRequest, schema: type[T]) -> T:
        raw = provider.generate_json(request, schema)
        return schema.model_validate(raw)

    def generate(self, request: AIRequest, schema: type[T]) -> AIResult[T]:
        attempts = 0
        max_attempts = 1 if self.primary.is_demo else 2  # Demo is deterministic: retrying can't help
        last_error = ""
        for _ in range(max_attempts):
            attempts += 1
            try:
                data = self._try(self.primary, request, schema)
                mode = "demo" if self.primary.is_demo else "llm"
                return AIResult(data, self.primary.name, mode, attempts)
            except (ProviderError, ValidationError) as exc:
                last_error = f"{type(exc).__name__}: {str(exc).splitlines()[0]}"

        if self.primary.is_demo:
            raise AIUnavailable(f"Demo provider failed for task {request.task!r}: {last_error}")

        reason = f"{self.primary.name} failed {attempts} times ({last_error}); used demo fallback"
        logger.warning("AI fallback for task %s: %s", request.task, reason)
        attempts += 1
        try:
            data = self._try(self.fallback, request, schema)
        except (ProviderError, ValidationError) as exc:
            raise AIUnavailable(f"All providers failed for task {request.task!r}: {exc}") from exc
        return AIResult(data, self.fallback.name, "demo", attempts, fallback_reason=reason)


def get_ai_service(settings: Optional[Settings] = None) -> AIService:
    primary, status = resolve_provider(settings or get_settings())
    return AIService(primary, status)


def get_ai_status(settings: Optional[Settings] = None) -> AIStatus:
    return resolve_provider(settings or get_settings())[1]
