"""Demo provider: deterministic, offline, rule/template based.

IMPORTANT: this is NOT a language model. It produces output with fixed
rules (for example keyword matching against industry templates). The UI
labels it "Demo AI mode" so nobody mistakes it for real AI generation.

Features register a handler per task name:

    @demo_handler("plan_project")
    def plan(request: AIRequest) -> dict: ...
"""
from typing import Any, Callable

from pydantic import BaseModel

from app.ai.providers.base import AIRequest, LLMProvider, ProviderError

DemoHandler = Callable[[AIRequest], dict[str, Any]]

_HANDLERS: dict[str, DemoHandler] = {}


def demo_handler(task: str) -> Callable[[DemoHandler], DemoHandler]:
    def register(fn: DemoHandler) -> DemoHandler:
        _HANDLERS[task] = fn
        return fn

    return register


def registered_demo_tasks() -> list[str]:
    return sorted(_HANDLERS)


class DemoProvider(LLMProvider):
    name = "demo"
    is_demo = True

    def generate_json(self, request: AIRequest, schema: type[BaseModel]) -> dict[str, Any]:
        handler = _HANDLERS.get(request.task)
        if handler is None:
            raise ProviderError(f"Demo provider has no handler for task {request.task!r}")
        return handler(request)
