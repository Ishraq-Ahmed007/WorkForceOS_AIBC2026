"""Ollama provider: a free language model running on this computer.

Only an Ollama server on this machine is ever called (see Settings.ollama_url),
so client messages never leave it. The answer is constrained by a JSON schema
and still checked by the caller; nothing a model writes is trusted.
"""
import json
import time
from threading import Lock
from typing import Any

import httpx
from pydantic import BaseModel

from app.ai.providers.base import AIRequest, LLMProvider, ProviderError, ProviderTimeout

STATUS_SECONDS = 20  # how long a "is it running?" answer is reused
_LIMITS = ("minLength", "maxLength", "minItems", "maxItems", "default")


def _plain_schema(node: Any) -> Any:
    """Length limits make Ollama's grammar slow or invalid; Pydantic checks them afterwards."""
    if isinstance(node, dict):
        return {k: _plain_schema(v) for k, v in node.items() if k not in _LIMITS}
    if isinstance(node, list):
        return [_plain_schema(v) for v in node]
    return node


class OllamaProvider(LLMProvider):
    name = "ollama"

    def __init__(self, url: str, model: str, timeout: float, transport: httpx.BaseTransport | None = None):
        self.url, self.model, self.timeout = url.rstrip("/"), model, timeout
        self._transport = transport  # tests pass a fake server here

    def _client(self, timeout: float) -> httpx.Client:
        # trust_env=False: a proxy setting on this computer must not catch local calls
        return httpx.Client(base_url=self.url, timeout=httpx.Timeout(timeout, connect=1.5), trust_env=False,
                            transport=self._transport)

    def problem(self) -> str | None:
        """None when the model is ready, otherwise a plain reason."""
        try:
            with self._client(3) as client:
                res = client.get("/api/tags")
                res.raise_for_status()
                names = {m.get("name", "") for m in res.json().get("models", [])}
        except (httpx.HTTPError, ValueError):
            return "Ollama isn't running on this computer"
        wanted = self.model if ":" in self.model else f"{self.model}:latest"
        if wanted not in names:
            return f"the model isn't downloaded yet (run: ollama pull {self.model})"
        return None

    def generate_json(self, request: AIRequest, schema: type[BaseModel]) -> dict[str, Any]:
        body = {
            "model": self.model,
            "messages": [{"role": "system", "content": request.system}, {"role": "user", "content": request.prompt}],
            "format": _plain_schema(schema.model_json_schema()),
            "stream": False,
            "keep_alive": "30m",  # stay loaded between messages: loading is the slow part
            "options": {"temperature": 0, "num_ctx": 8192, "num_predict": 900},
        }
        try:
            with self._client(self.timeout) as client:
                res = client.post("/api/chat", json=body)
        except httpx.TimeoutException as exc:
            raise ProviderTimeout(f"no answer within {self.timeout:g} seconds") from exc
        except httpx.HTTPError as exc:
            raise ProviderError("Ollama stopped answering") from exc
        if res.status_code != 200:
            raise ProviderError(f"Ollama answered with error {res.status_code}")
        try:
            answer = json.loads(res.json()["message"]["content"])
        except (ValueError, KeyError, TypeError) as exc:
            raise ProviderError("the answer was not valid JSON") from exc
        if not isinstance(answer, dict):
            raise ProviderError("the answer was not a JSON object")
        return answer


_status: dict[tuple[str, str], tuple[float, str | None]] = {}
_status_lock = Lock()


def cached_problem(provider: OllamaProvider) -> str | None:
    """`problem()`, asked at most every few seconds (every page load needs the status)."""
    key = (provider.url, provider.model)
    with _status_lock:
        known = _status.get(key)
        if known and time.monotonic() - known[0] < STATUS_SECONDS:
            return known[1]
    problem = provider.problem()
    with _status_lock:
        _status[key] = (time.monotonic(), problem)
    return problem


def forget_status() -> None:
    with _status_lock:
        _status.clear()
