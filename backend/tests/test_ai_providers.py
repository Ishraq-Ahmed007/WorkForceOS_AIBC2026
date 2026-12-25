"""AI provider layer tests. No test here may touch the network."""
import socket
import warnings

import pytest
from pydantic import BaseModel

from app.ai.providers.base import AIRequest, LLMProvider
from app.ai.providers.demo import DemoProvider, demo_handler
from app.ai.service import AIService, AIStatus, AIUnavailable, resolve_provider
from app.config import Settings, get_settings

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from fastapi.testclient import TestClient

# The autouse `no_network` guard lives in conftest.py and applies to every test.
def test_network_guard_blocks_external_hosts():
    with pytest.raises(AssertionError, match="Network access attempted"):
        socket.create_connection(("api.anthropic.com", 443), timeout=1)


class Greeting(BaseModel):
    message: str
    length: int


@demo_handler("test_greet")
def _greet(request: AIRequest) -> dict:
    name = request.context["name"]
    return {"message": f"Hello {name}", "length": len(name)}


@demo_handler("test_broken")
def _broken(request: AIRequest) -> dict:
    return {"message": 123}  # invalid on purpose


class FlakyProvider(LLMProvider):
    """Stands in for a real LLM: returns bad output `failures` times, then good output."""

    name = "flaky"

    def __init__(self, failures: int):
        self.failures = failures
        self.calls = 0

    def generate_json(self, request, schema):
        self.calls += 1
        if self.calls <= self.failures:
            return {"wrong": "shape"}
        return {"message": "from flaky", "length": 5}


LLM_STATUS = AIStatus("flaky", "flaky", "llm", None)


def settings(**overrides) -> Settings:
    return Settings(_env_file=None, **overrides)


# ------------------------------------------------------- provider selection
def test_default_is_demo():
    provider, status = resolve_provider(settings())
    assert isinstance(provider, DemoProvider)
    assert (status.mode, status.active_provider, status.configured_provider) == ("demo", "demo", "demo")


def test_unknown_provider_falls_back_to_the_built_in_rules_with_a_reason():
    for name in ("anthropic", "openai_compat", "something-else"):  # paid services are never used
        provider, status = resolve_provider(settings(llm_provider=name))
        assert provider.is_demo and status.mode == "demo"
        assert status.reason == f"unknown LLM_PROVIDER {name!r}"


def test_settings_have_no_paid_ai_keys():
    fields = set(Settings.model_fields)
    assert not any("anthropic" in f or "openai" in f for f in fields), fields
    assert {f for f in fields if "api_key" in f} == {"gemini_api_key"}  # Google's free plan, off by default


# -------------------------------------------------------------- generation
def test_demo_output_is_validated_and_deterministic():
    service = AIService(*resolve_provider(settings()))
    request = AIRequest(task="test_greet", context={"name": "Nova"})
    first, second = service.generate(request, Greeting), service.generate(request, Greeting)
    assert first.data == Greeting(message="Hello Nova", length=4) == second.data
    assert (first.provider, first.mode, first.attempts, first.fallback_reason) == ("demo", "demo", 1, None)


def test_invalid_demo_output_raises_instead_of_returning_garbage():
    service = AIService(*resolve_provider(settings()))
    with pytest.raises(AIUnavailable):
        service.generate(AIRequest(task="test_broken"), Greeting)


def test_unknown_demo_task_raises():
    service = AIService(*resolve_provider(settings()))
    with pytest.raises(AIUnavailable, match="no handler"):
        service.generate(AIRequest(task="does_not_exist"), Greeting)


def test_llm_valid_on_retry_uses_llm_output():
    flaky = FlakyProvider(failures=1)
    result = AIService(flaky, LLM_STATUS).generate(AIRequest(task="test_greet", context={"name": "A"}), Greeting)
    assert (result.provider, result.mode, result.attempts, flaky.calls) == ("flaky", "llm", 2, 2)
    assert result.data.message == "from flaky"


def test_llm_invalid_twice_falls_back_to_demo_and_says_so():
    flaky = FlakyProvider(failures=99)
    result = AIService(flaky, LLM_STATUS).generate(AIRequest(task="test_greet", context={"name": "Ana"}), Greeting)
    assert flaky.calls == 2  # exactly one retry
    assert (result.provider, result.mode, result.attempts) == ("demo", "demo", 3)
    assert result.data.message == "Hello Ana"
    assert "flaky failed 2 times" in result.fallback_reason


# --------------------------------------------------------------------- API
@pytest.fixture
def unknown_provider(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_status_endpoints_report_demo_mode_honestly(unknown_provider):
    from app.main import app

    client = TestClient(app)
    for body in (client.get("/api/ai/status").json(), client.get("/api/health").json()["ai"]):
        assert body["mode"] == "demo" and body["configured_provider"] == "anthropic"
        assert body["reason"] == "unknown LLM_PROVIDER 'anthropic'"
