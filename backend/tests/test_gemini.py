"""The Gemini path, against a fake Google server: no test uses the network or a real key."""
import json
import logging
from datetime import date

import httpx
import pytest
from pydantic import SecretStr

from app.ai.providers.gemini import GeminiProvider
from app.ai.service import AIService, AIStatus, AIUnavailable, resolve_provider
from app.config import Settings
from app.modules.memory.redaction import mask
from app.modules.promisedesk import ai_extraction, service
from tests.conftest import MANAGER

KEY, MODEL = "test-key-not-real-123", "gemini-3.5-flash-lite"
SKILLS = ["UI/UX Design", "Technical Writing"]
MESSAGE = "Can you deliver a Bangla product demo and train our staff by Thursday?"
GOOD = [{"title": "Demo", "quote": "deliver a Bangla product demo", "date_words": None, "skill": None},
        {"title": "Staff training", "quote": "train our staff by Thursday", "date_words": "Thursday", "skill": None}]


class FakeGoogle:
    def __init__(self, reply):
        self.reply, self.requests = reply, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        if isinstance(self.reply, Exception):
            raise self.reply
        if isinstance(self.reply, tuple):
            return httpx.Response(self.reply[0], json={"error": {"message": self.reply[1]}})
        if isinstance(self.reply, dict):
            return httpx.Response(200, json=self.reply)
        text = json.dumps({"promises": self.reply})
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": text}]}, "finishReason": "STOP"}]})

    def service(self):
        provider = GeminiProvider(SecretStr(KEY), MODEL, 20, transport=httpx.MockTransport(self))
        return AIService(provider, AIStatus("gemini", "gemini", "llm", None, MODEL))

    def ask(self, text=MESSAGE):
        return self.service().ask_model(
            ai_extraction.request_for(text, SKILLS), ai_extraction.answer_schema(SKILLS),
            lambda a: ai_extraction.to_commitments(a, text, SKILLS, date(2026, 12, 25)))


def test_gemini_needs_to_be_chosen_and_needs_a_key():
    assert resolve_provider(Settings(_env_file=None, gemini_api_key=KEY))[1].active_provider == "demo"
    provider, status = resolve_provider(Settings(_env_file=None, llm_provider="gemini"))
    assert provider.is_demo and "GEMINI_API_KEY" in status.reason
    settings = Settings(_env_file=None, llm_provider="gemini", gemini_api_key=KEY)
    provider, status = resolve_provider(settings)
    assert (status.active_provider, status.mode, status.model) == ("gemini", "llm", MODEL) and provider.is_online
    assert KEY not in repr(settings) and KEY not in json.dumps(status.public_dict())


def test_the_request_follows_googles_format_and_the_key_is_only_a_header():
    fake = FakeGoogle(GOOD)
    found, attempts = fake.ask()
    assert [c.requested_date for c in found] == [date(2026, 12, 31)] * 2 and attempts == 1
    sent = fake.requests[0]
    assert str(sent.url) == f"https://generativelanguage.googleapis.com/v1beta/models/{MODEL}:generateContent"
    assert sent.headers["x-goog-api-key"] == KEY and KEY.encode() not in sent.content
    config = json.loads(sent.content)["generationConfig"]
    assert config["responseMimeType"] == "application/json" and "promises" in config["responseJsonSchema"]["properties"]


@pytest.mark.parametrize("reply, reason, calls", [
    ((400, "API key not valid. [API_KEY_INVALID]"), "refused the key", 1),
    ((403, "denied"), "refused the key", 1),
    ((404, "no such model"), "doesn't know the model", 1),
    ((429, "quota"), "free plan's limit", 1),
    (httpx.ConnectError("offline"), "check the internet connection", 2),
    (httpx.ReadTimeout("slow"), "gave no answer within 20 seconds", 1),
    ((503, "overloaded"), "answered with error 503", 2),  # worth one more try
    ({"promptFeedback": {"blockReason": "SAFETY"}}, "gave no usable answer", 2),
    ([{"title": "Website", "quote": "build a website", "date_words": None, "skill": None}], "didn't pass the checks", 2),
])
def test_problems_have_plain_reasons_and_never_show_the_key(reply, reason, calls, caplog):
    fake = FakeGoogle(reply)
    with caplog.at_level(logging.DEBUG), pytest.raises(AIUnavailable) as err:
        fake.ask()
    assert reason in str(err.value) and str(err.value).startswith("Gemini") and len(fake.requests) == calls
    assert KEY not in str(err.value) and KEY not in caplog.text


def test_mask_keeps_every_position():
    text = "Mail ana@client.example or call +880 1711-000111. Password: hunter2! Due 2026-12-31."
    hidden = mask(text)
    assert len(hidden) == len(text) and hidden.index("Due 2026-12-31") == text.index("Due 2026-12-31")
    assert not any(secret in hidden for secret in ("ana@", "1711", "hunter2"))


def test_contact_details_never_reach_google_but_stay_in_the_saved_message(client, monkeypatch):
    body = "Please send the report to ana@client.example by Thursday. My number is 01711000111."
    fake = FakeGoogle([{"title": "Report", "quote": "send the report to ███ by Thursday", "date_words": "Thursday", "skill": None}])
    monkeypatch.setattr(service, "get_ai_service", fake.service)
    made = client.post("/api/promisedesk/clients", headers=MANAGER, json={"name": "Riverstone"}).json()
    result = client.post("/api/promisedesk/requests", headers=MANAGER, json={"client_id": made["id"], "body": body}).json()
    sent = fake.requests[0].content.decode()
    assert "ana@client" not in sent and "01711" not in sent and "Riverstone" not in sent
    assert result["ai_model"] == MODEL and result["body"] == body
    assert result["commitments"][0]["source_phrase"] == "send the report to ana@client.example by Thursday"


def test_when_the_internet_is_down_the_rules_answer(client, monkeypatch):
    fake = FakeGoogle(httpx.ConnectError("offline"))
    monkeypatch.setattr(service, "get_ai_service", fake.service)
    made = client.post("/api/promisedesk/clients", headers=MANAGER, json={"name": "Riverstone"}).json()
    result = client.post("/api/promisedesk/requests", headers=MANAGER, json={"client_id": made["id"], "body": MESSAGE}).json()
    assert result["ai_model"] is None and len(result["commitments"]) == 2
    assert "Gemini can't be reached; check the internet connection" in result["fallback_reason"]


def test_gemini_recovers_from_connection_error():
    class RecoveringGoogle(FakeGoogle):
        def __call__(self, request):
            if not self.requests:
                self.requests.append(request)
                raise httpx.ConnectError("connection reset")
            return super().__call__(request)

    fake = RecoveringGoogle(GOOD)
    found, attempts = fake.ask()
    assert len(found) == 2
    assert len(fake.requests) == 2
    assert attempts == 1


def test_separate_deliverable_does_not_inherit_earlier_deadline():
    from app.modules.promisedesk import extraction

    text = (
        "The Eid campaign went great. Next we'd like five Facebook "
        "posts by Sunday, and someone to look after our page."
    )
    expected = [date(2026, 12, 27), None]

    for page_date in (None, "Sunday"):
        fake = FakeGoogle([
            {
                "title": "Facebook posts",
                "quote": "five Facebook posts by Sunday",
                "date_words": "Sunday",
                "skill": None,
            },
            {
                "title": "Page management",
                "quote": "someone to look after our page",
                "date_words": page_date,
                "skill": None,
            },
        ])
        found, _ = fake.ask(text)
        assert [item.requested_date for item in found] == expected

    found = extraction.extract(text, SKILLS, date(2026, 12, 25))
    assert [item.requested_date for item in found] == expected


def test_acknowledgements_do_not_create_commitments():
    from app.modules.promisedesk import extraction

    text = "Thanks, everything looks perfect. Talk soon!"
    assert extraction.extract(text, SKILLS, date(2026, 12, 25)) == []

    found, _ = FakeGoogle([]).ask(text)
    assert found == []
