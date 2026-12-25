"""Google Gemini provider: an online model, used through Google's free plan.

Unlike Ollama, this sends text to Google, and on the free plan Google may use it to improve
its products. So it is off unless the owner chooses it, callers hide contact details first
(memory.redaction.mask), and the screen says where the message goes. The key travels in a
header only: never in a URL, a log line or an error message.
"""
import json
import time
from typing import Any

import httpx
from pydantic import BaseModel, SecretStr

from app.ai.providers.base import AIRequest, LLMProvider, ProviderError, ProviderTimeout, ProviderUnavailable
from app.ai.providers.ollama import plain_schema

BASE_URL = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider(LLMProvider):
    name = "gemini"
    label = "Gemini"
    is_online = True

    def __init__(self, key: SecretStr, model: str, timeout: float, transport: httpx.BaseTransport | None = None):
        self._key, self.model, self.timeout = key, model, timeout
        self._transport = transport  # tests pass a fake server here

    def _send(self, method: str, path: str, body: dict | None = None) -> httpx.Response:
        try:
            with httpx.Client(timeout=httpx.Timeout(self.timeout, connect=5), transport=self._transport) as client:
                for attempt in range(2):
                    try:
                        res = client.request(
                            method,
                            f"{BASE_URL}/{path}",
                            json=body,
                            headers={"x-goog-api-key": self._key.get_secret_value()},
                        )
                        break
                    except httpx.ConnectError:
                        if attempt == 1:
                            raise
                        time.sleep(0.25)
        except httpx.ConnectTimeout as exc:
            raise ProviderUnavailable("can't be reached; check the internet connection") from exc
        except httpx.TimeoutException as exc:
            raise ProviderTimeout(f"gave no answer within {self.timeout:g} seconds") from exc
        except httpx.HTTPError as exc:
            raise ProviderUnavailable("can't be reached; check the internet connection") from exc
        if res.status_code == 200:
            return res
        if res.status_code in (401, 403) or (res.status_code == 400 and "API_KEY" in res.text):
            raise ProviderUnavailable("refused the key; check GEMINI_API_KEY")
        if res.status_code == 404:
            raise ProviderUnavailable(f"doesn't know the model {self.model}; check GEMINI_MODEL")
        if res.status_code == 429:
            raise ProviderUnavailable("reached the free plan's limit for now")
        raise ProviderError(f"answered with error {res.status_code}")

    def problem(self) -> str | None:
        """None when the key and model work, otherwise a plain reason. Uses the network."""
        if not self._key.get_secret_value():
            return "no key is set (GEMINI_API_KEY)"
        try:
            self._send("GET", f"models/{self.model}")
        except ProviderError as exc:
            return f"Gemini {exc}"
        return None

    def generate_json(self, request: AIRequest, schema: type[BaseModel]) -> dict[str, Any]:
        res = self._send("POST", f"models/{self.model}:generateContent", {
            "systemInstruction": {"parts": [{"text": request.system}]},
            "contents": [{"role": "user", "parts": [{"text": request.prompt}]}],
            "generationConfig": {
                "responseMimeType": "application/json",
                "responseJsonSchema": plain_schema(schema.model_json_schema()),
                "maxOutputTokens": 4096,
            },
        })
        try:
            parts = res.json()["candidates"][0]["content"]["parts"]
            answer = json.loads("".join(p.get("text", "") for p in parts if not p.get("thought")))
        except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
            raise ProviderError("gave no usable answer") from exc
        if not isinstance(answer, dict):
            raise ProviderError("gave no usable answer")
        return answer
