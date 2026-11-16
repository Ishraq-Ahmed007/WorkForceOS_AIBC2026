"""Real LLM providers: registered, but deliberately NOT enabled in this phase.

No network calls are made from this module. Connecting a real (paid) AI
API is a separate milestone that needs the project owner's explicit
permission. Until then these classes refuse to run, and the provider
factory never selects them (it falls back to the Demo provider and says why).
"""
from typing import Any

from pydantic import BaseModel

from app.ai.providers.base import AIRequest, LLMProvider, ProviderError

NOT_ENABLED = "real LLM integration is not enabled in this phase (requires explicit approval)"


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def generate_json(self, request: AIRequest, schema: type[BaseModel]) -> dict[str, Any]:
        raise ProviderError(NOT_ENABLED)


class OpenAICompatProvider(LLMProvider):
    name = "openai_compat"

    def generate_json(self, request: AIRequest, schema: type[BaseModel]) -> dict[str, Any]:
        raise ProviderError(NOT_ENABLED)
