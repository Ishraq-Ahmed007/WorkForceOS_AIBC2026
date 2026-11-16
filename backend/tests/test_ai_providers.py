"""AI provider layer tests. No test here may touch the network."""
import socket
import warnings

import pytest
from pydantic import BaseModel, SecretStr

from app.ai.providers.base import AIRequest, LLMProvider, ProviderError
from app.ai.providers.demo import DemoProvider, demo_handler
from app.ai.providers.llm import NOT_ENABLED, AnthropicProvider, OpenAICompatProvider
from app.ai.service import AIService, AIStatus, AIUnavailable, resolve_provider
from app.config import Settings, get_settings

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from fastapi.testclient import TestClient

FAKE_KEY = "sk-test-NOT-A-REAL-KEY-1234567890"


LOOPBACK = {"127.0.0.1", "::1", "localhost"}


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Any attempt to connect to a non-local address fails the test.

    Loopback stays allowed: on Windows the in-process test client uses a
    127.0.0.1 socket pair internally. Nothing can reach an external API.
    """
    real_connect, real_create = socket.socket.connect, socket.create_connection

    def host_of(address):
        return address[0] if isinstance(address, tuple) else address

    def guarded_connect(sock, address, *args, **kwargs):
        if host_of(address) not in LOOPBACK:
            raise AssertionError(f"Network access attempted during AI tests: {address!r}")
        return real_connect(sock, address, *args, **kwargs)

    def guarded_create(address, *args, **kwargs):
        if host_of(address) not in LOOPBACK:
            raise AssertionError(f"Network access attempted during AI tests: {address!r}")
        return real_create(address, *args, **kwargs)

    monkeypatch.setattr(socket.socket, "connect", guarded_connect)
    monkeypatch.setattr(socket, "create_connection", guarded_create)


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


@pytest.mark.parametrize(
    "overrides, reason_part",
    [
        ({"llm_provider": "anthropic"}, "ANTHROPIC_API_KEY is not set"),
        ({"llm_provider": "openai_compat", "openai_compat_api_key": FAKE_KEY}, "OPENAI_COMPAT_BASE_URL"),
        ({"llm_provider": "something-else"}, "unknown LLM_PROVIDER"),
    ],
)
def test_misconfigured_provider_falls_back_to_demo_with_reason(overrides, reason_part):
    provider, status = resolve_provider(settings(**overrides))
    assert provider.is_demo and status.mode == "demo"
    assert reason_part in status.reason


def test_real_provider_with_key_is_still_not_enabled_in_this_phase():
    for overrides in (
        {"llm_provider": "anthropic", "anthropic_api_key": FAKE_KEY},
        {"llm_provider": "openai_compat", "openai_compat_api_key": FAKE_KEY,
         "openai_compat_base_url": "https://example.invalid", "openai_compat_model": "m"},
    ):
        provider, status = resolve_provider(settings(**overrides))
        assert provider.is_demo and status.mode == "demo" and status.reason == NOT_ENABLED


def test_real_provider_classes_refuse_to_run():
    for cls in (AnthropicProvider, OpenAICompatProvider):
        with pytest.raises(ProviderError, match="not enabled"):
            cls().generate_json(AIRequest(task="x"), Greeting)


# ------------------------------------------------------------------ secrets
def test_api_keys_never_leak():
    s = settings(llm_provider="anthropic", anthropic_api_key=FAKE_KEY)
    assert isinstance(s.anthropic_api_key, SecretStr)
    assert FAKE_KEY not in repr(s) and FAKE_KEY not in str(s)
    _, status = resolve_provider(s)
    assert FAKE_KEY not in str(status.public_dict())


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
def anthropic_without_key(monkeypatch):
    monkeypatch.setenv("LLM_PROVIDER", "anthropic")
    monkeypatch.setenv("ANTHROPIC_API_KEY", "")
    get_settings.cache_clear()
    yield
    get_settings.cache_clear()


def test_status_endpoints_report_demo_mode_honestly(anthropic_without_key):
    from app.main import app

    client = TestClient(app)
    for body in (client.get("/api/ai/status").json(), client.get("/api/health").json()["ai"]):
        assert body["mode"] == "demo" and body["configured_provider"] == "anthropic"
        assert body["reason"] == "ANTHROPIC_API_KEY is not set"
