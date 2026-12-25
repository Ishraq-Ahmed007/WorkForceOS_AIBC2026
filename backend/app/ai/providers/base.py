"""Provider-independent AI interface.

Every provider answers an `AIRequest` with a plain dict. The caller (see
app.ai.service) validates that dict against a Pydantic schema, so no
unvalidated AI output ever reaches business logic.
"""
from abc import ABC, abstractmethod
from typing import Any

from pydantic import BaseModel, Field


class AIRequest(BaseModel):
    """What we ask an AI provider to do.

    task:    a stable name such as "plan_project", used by the Demo provider
             to pick its deterministic handler and by LLM providers to pick
             a prompt template.
    system:  how to do the task (used by language models).
    prompt:  the task's input text (used by language models).
    context: structured input data (used by the Demo provider and to build prompts).
    """

    task: str
    system: str = ""
    prompt: str = ""
    context: dict[str, Any] = Field(default_factory=dict)


class ProviderError(RuntimeError):
    """A provider could not produce an answer (network error, refusal, not enabled...)."""


class ProviderUnavailable(ProviderError):
    """Asking again right away can't help (no internet, refused key, limit reached), so it isn't retried."""


class ProviderTimeout(ProviderUnavailable):
    """The provider was too slow. Asking again would only double the wait."""


class LLMProvider(ABC):
    name: str = "base"
    label: str = "the AI"  # how messages to people name it; errors read as "<label> <error>"
    is_demo: bool = False
    is_online: bool = False  # True when text leaves this computer

    @abstractmethod
    def generate_json(self, request: AIRequest, schema: type[BaseModel]) -> dict[str, Any]:
        """Return a dict intended to match `schema`. Validation happens in the caller."""
