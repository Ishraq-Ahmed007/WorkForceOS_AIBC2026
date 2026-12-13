"""Provider selection + safe generation.

`resolve_provider(settings)` decides which provider is active and explains
why. Today the only provider is the built-in rules ("demo": deterministic,
offline, not a language model). A free local Ollama provider comes later;
paid AI services are never used.

`AIService.generate(request, schema)`:
  1. asks the active provider for JSON,
  2. validates it against the Pydantic `schema`,
  3. on failure retries once (language-model providers only; rules are deterministic),
  4. then falls back to the built-in rules and records `fallback_reason`,
  5. raises AIUnavailable if nothing produces valid output.
It never returns unvalidated data.
"""
import logging
from dataclasses import asdict, dataclass
from typing import Generic, Literal, Optional, TypeVar

from pydantic import BaseModel, ValidationError

from app.ai.providers.base import AIRequest, LLMProvider, ProviderError
from app.ai.providers.demo import DemoProvider
from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

KNOWN_PROVIDERS = ("demo",)


class AIUnavailable(RuntimeError):
    """No provider could produce valid output."""


@dataclass(frozen=True)
class AIStatus:
    configured_provider: str  # what LLM_PROVIDER says
    active_provider: str  # what is actually used
    mode: Literal["demo", "llm"]
    reason: Optional[str]  # why the built-in rules are active (None when a language model is active)

    def public_dict(self) -> dict:
        """Safe to send to the browser: never contains keys or URLs."""
        return asdict(self)


def resolve_provider(settings: Settings) -> tuple[LLMProvider, AIStatus]:
    configured = settings.llm_provider.strip().lower()
    if configured == "demo":
        reason = "LLM_PROVIDER is set to 'demo'"
    else:
        reason = f"unknown LLM_PROVIDER {configured!r}"
    return DemoProvider(), AIStatus(configured, "demo", "demo", reason)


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
