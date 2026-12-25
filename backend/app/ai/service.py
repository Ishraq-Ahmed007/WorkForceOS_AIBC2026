"""Provider selection + safe generation.

`resolve_provider(settings)` decides which provider is active and explains
why. There are three: the built-in rules ("demo": deterministic, offline, not a
language model), a free language model on this computer ("ollama") and Google's
free plan ("gemini", online). Paid AI services are never used. If the chosen
model isn't ready, the rules answer.

`AIService.generate(request, schema)`:
  1. asks the active provider for JSON,
  2. validates it against the Pydantic `schema`,
  3. on failure retries once (language-model providers only; rules are deterministic),
  4. then falls back to the built-in rules and records `fallback_reason`,
  5. raises AIUnavailable if nothing produces valid output.
It never returns unvalidated data.

`AIService.ask_model(request, schema, check)` is steps 1-3 only, for features whose
rules don't go through a provider. `check` compares the answer with the facts.
"""
import logging
from dataclasses import asdict, dataclass
from typing import Any, Callable, Generic, Literal, Optional, TypeVar

from pydantic import BaseModel, ValidationError

from app.ai.providers.base import AIRequest, LLMProvider, ProviderError, ProviderUnavailable
from app.ai.providers.demo import DemoProvider
from app.ai.providers.gemini import GeminiProvider
from app.ai.providers.ollama import OllamaProvider, cached_problem
from app.config import Settings, get_settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

KNOWN_PROVIDERS = ("demo", "ollama", "gemini")


class AIUnavailable(RuntimeError):
    """No provider could produce valid output."""


@dataclass(frozen=True)
class AIStatus:
    configured_provider: str  # what LLM_PROVIDER says
    active_provider: str  # what is actually used
    mode: Literal["demo", "llm"]
    reason: Optional[str]  # why the built-in rules are active (None when a language model is active)
    model: Optional[str] = None  # the language model in use, if any

    def public_dict(self) -> dict:
        """Safe to send to the browser: never contains keys or URLs."""
        return asdict(self)


def resolve_provider(settings: Settings) -> tuple[LLMProvider, AIStatus]:
    configured = settings.llm_provider.strip().lower()
    if configured == "ollama":
        provider = OllamaProvider(settings.ollama_url, settings.ollama_model, settings.ollama_timeout_seconds)
        problem = cached_problem(provider)
        if problem is None:
            return provider, AIStatus(configured, "ollama", "llm", None, settings.ollama_model)
        return DemoProvider(), AIStatus(configured, "demo", "demo", problem)
    if configured == "gemini":
        if settings.gemini_api_key.get_secret_value():  # whether it works shows on first use: no network call here
            return (GeminiProvider(settings.gemini_api_key, settings.gemini_model, settings.gemini_timeout_seconds),
                    AIStatus(configured, "gemini", "llm", None, settings.gemini_model))
        return DemoProvider(), AIStatus(configured, "demo", "demo", "no Gemini key is set (GEMINI_API_KEY)")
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

    def ask_model(self, request: AIRequest, schema: type[T], check: Callable[[T], Any]) -> tuple[Any, int]:
        """Ask the language model, retrying once. Returns (what `check` returned, attempts).

        `check` raises ValueError when the answer doesn't fit the facts. Raises AIUnavailable with a
        plain reason when no usable answer came; the caller then uses its own rules.
        """
        if self.primary.is_demo:
            raise AIUnavailable(self.status.reason or "no language model is active")
        label, problem = self.primary.label, ""
        for attempt in (1, 2):
            try:
                return check(self._try(self.primary, request, schema)), attempt
            except ProviderUnavailable as exc:
                logger.warning("AI unavailable for task %s: %s", request.task, exc)
                raise AIUnavailable(f"{label} {exc}") from exc
            except ProviderError as exc:
                problem = f"{label} {exc}"
                logger.warning("AI attempt %s failed for task %s: %s", attempt, request.task, exc)
            except ValueError as exc:  # includes pydantic's ValidationError
                problem = f"{label}'s answer didn't pass the checks"
                logger.warning("AI answer %s refused for task %s: %s", attempt, request.task, str(exc).splitlines()[0])
        raise AIUnavailable(problem)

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
