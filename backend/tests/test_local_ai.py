"""The local AI (Ollama) path, against a fake Ollama server: no test needs a model or the network."""
import json
from datetime import date

import httpx
import pytest
from pydantic import ValidationError

from app.ai.providers import ollama
from app.ai.providers.ollama import OllamaProvider
from app.ai.service import AIService, AIStatus, AIUnavailable, resolve_provider
from app.config import Settings
from app.modules.promisedesk import ai_extraction, service
from tests.conftest import EMPLOYEE, MANAGER

FRIDAY, THURSDAY, SUNDAY = date(2026, 12, 25), date(2026, 12, 31), date(2026, 12, 27)
MODEL = "qwen3:4b-instruct"
SKILLS = ["Video Editing", "Training", "Bangla Copywriting"]
MESSAGE = "Can you deliver a Bangla product demo and train our staff by Thursday?"


def promise(title, quote, date_words=None, skill=None):
    return {"title": title, "quote": quote, "date_words": date_words, "skill": skill}


GOOD = [promise("Bangla product demo", "deliver a Bangla product demo", "Thursday"),
        promise("staff training", "train our staff by Thursday", "Thursday", "Training")]


class FakeOllama:
    """Answers /api/tags and /api/chat like Ollama does. `answers` are used in order; the last one repeats."""

    def __init__(self, *answers, models=(MODEL,)):
        self.answers, self.models, self.requests = list(answers), models, []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": m} for m in self.models]})
        self.requests.append(json.loads(request.content))
        answer = self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]
        if isinstance(answer, Exception):
            raise answer
        if isinstance(answer, int):
            return httpx.Response(answer)
        content = answer if isinstance(answer, str) else json.dumps({"promises": answer})
        return httpx.Response(200, json={"message": {"role": "assistant", "content": content}})

    def provider(self):
        return OllamaProvider("http://127.0.0.1:11434", MODEL, 60, transport=httpx.MockTransport(self))

    def service(self):
        return AIService(self.provider(), AIStatus("ollama", "ollama", "llm", None, MODEL))


def read(text, *answers, today=FRIDAY):
    fake = FakeOllama(*answers)
    found, attempts = fake.service().ask_model(
        ai_extraction.request_for(text, SKILLS), ai_extraction.answer_schema(SKILLS),
        lambda a: ai_extraction.to_commitments(a, text, SKILLS, today))
    return found, attempts, fake


# ----------------------------------------------------------------- settings and status
@pytest.fixture(autouse=True)
def fresh_status():
    ollama.forget_status()
    yield
    ollama.forget_status()


def test_only_this_computer_can_be_asked():
    assert Settings(ollama_url="http://localhost:11434").ollama_url
    for url in ("https://ollama.com", "http://192.168.0.7:11434", "http://127.0.0.1.evil.example"):
        with pytest.raises(ValidationError):
            Settings(ollama_url=url)


def test_status_says_why_the_rules_are_used(monkeypatch):
    settings = Settings(_env_file=None, llm_provider="ollama", ollama_url="http://127.0.0.1:9")  # nothing listens there
    provider, status = resolve_provider(settings)
    assert provider.is_demo and status.mode == "demo" and status.reason == "Ollama isn't running on this computer"
    assert "ollama pull" in FakeOllama([], models=("llama3.2:3b",)).provider().problem()
    assert FakeOllama([]).provider().problem() is None


# ----------------------------------------------------------------- the request and the checks
def test_the_model_is_asked_for_json_with_this_workspaces_skills():
    found, attempts, fake = read(MESSAGE, GOOD)
    sent = fake.requests[0]
    assert sent["model"] == MODEL and sent["stream"] is False and sent["options"]["temperature"] == 0
    schema = json.dumps(sent["format"])
    assert "Video Editing" in schema and "maxLength" not in schema
    assert MESSAGE in sent["messages"][1]["content"] and attempts == 1
    assert [(c.title, c.requested_date, c.needed_skills) for c in found] == [
        ("Bangla product demo", THURSDAY, ("Video Editing",)), ("Staff training", THURSDAY, ("Training",))]
    for c in found:
        assert MESSAGE[c.source_start:c.source_end] == c.source_phrase


def test_invented_words_are_refused_then_retried_once():
    invented = [promise("Website", "build us a website by Monday", "Monday")]
    found, attempts, fake = read(MESSAGE, invented, GOOD)
    assert attempts == 2 and len(found) == 2 and len(fake.requests) == 2
    with pytest.raises(AIUnavailable, match="didn't pass the checks"):
        read(MESSAGE, invented)


@pytest.mark.parametrize("bad", [
    "not json", '{"promises": "none"}', 500,
    [],  # the message clearly asks for work
    [promise("Demo", "Bangla product demo and train our staff"), promise("Training", "train our staff")],  # overlap
    [promise("Demo", "Bangla product demo", "next Monday morning")],  # date words that aren't there
])
def test_bad_answers_are_never_used(bad):
    with pytest.raises(AIUnavailable):
        read(MESSAGE, bad)


def test_a_slow_model_is_not_asked_twice():
    fake = FakeOllama(httpx.ReadTimeout("slow"))
    with pytest.raises(AIUnavailable, match="gave no answer within 60 seconds"):
        fake.service().ask_model(ai_extraction.request_for(MESSAGE, SKILLS), ai_extraction.answer_schema(SKILLS), lambda a: a)
    assert len(fake.requests) == 1


def test_dates_come_from_the_clients_words():
    text = "We need the jingle by Thursday and the radio script by the end of the month"
    found, *_ = read(text, [promise("Jingle", "the jingle by Thursday", "the end of the month"),
                            promise("Radio script", "the radio script", "the end of the month", "Bangla Copywriting")])
    assert found[0].requested_date == THURSDAY  # the quoted words win over a mixed-up answer
    assert found[1].requested_date is None and "isn't an exact day" in found[1].explanation
    # a skill the rules don't know the words for comes from the model
    assert found[1].needed_skills == ("Bangla Copywriting",)


def test_a_missing_date_is_borrowed_from_the_same_sentence_only():
    found, *_ = read(MESSAGE, [promise("Demo", "deliver a Bangla product demo"), promise("Training", "train our staff")])
    assert [c.requested_date for c in found] == [THURSDAY, THURSDAY]
    assert all("rest of the sentence" in c.explanation for c in found)


def test_bangla_quotes_match_either_spelling():
    text = "রবিবারের মধ্যে ওয়েবসাইটের কাজ চাই"
    typed = text if "\u09df" in text else text.replace("\u09af\u09bc", "\u09df")
    found, *_ = read(typed, [promise("Website work", "রবিবারের মধ্যে ও\u09af\u09bcেবসাইটের কাজ চাই", "রবিবারের")])
    assert found[0].requested_date == SUNDAY and found[0].source_phrase == typed


# ----------------------------------------------------------------- through the API
def _use(monkeypatch, fake):
    monkeypatch.setattr(service, "get_ai_service", fake.service)


def _post(client, body=MESSAGE):
    made = client.post("/api/promisedesk/clients", headers=MANAGER, json={"name": "Riverstone"}).json()
    res = client.post("/api/promisedesk/requests", headers=MANAGER, json={"client_id": made["id"], "body": body})
    assert res.status_code == 201, res.text
    return res.json()


def test_the_request_says_which_ai_read_it_and_the_run_is_logged(client, monkeypatch):
    _use(monkeypatch, FakeOllama([promise("Demo", "deliver a Bangla product demo"), promise("Training", "train our staff")]))
    result = _post(client)
    assert result["ai_model"] == MODEL and result["fallback_reason"] is None and len(result["commitments"]) == 2
    assert all(c["status"] == "draft" for c in result["commitments"])  # a person still decides
    run = client.get("/api/agent/runs", headers=MANAGER).json()[0]
    assert (run["playbook"], run["model"], run["status"]) == ("promisedesk-extract", MODEL, "completed")
    assert MESSAGE not in json.dumps(run)
    assert client.get("/api/agent/runs", headers=EMPLOYEE).status_code == 403


def test_when_the_model_fails_the_rules_answer_and_say_so(client, monkeypatch):
    _use(monkeypatch, FakeOllama(httpx.ReadTimeout("slow")))
    result = _post(client)
    assert result["ai_model"] is None and len(result["commitments"]) == 2
    assert "no answer within 60 seconds" in result["fallback_reason"]
    run = client.get("/api/agent/runs", headers=MANAGER).json()[0]
    assert run["status"] == "failed" and run["model"] == MODEL


def test_no_allowance_means_the_model_is_not_asked(client, monkeypatch):
    fake = FakeOllama(GOOD)
    _use(monkeypatch, fake)
    monkeypatch.setattr(service, "ai_actions_left", lambda db, org_id: False)
    result = _post(client)
    assert fake.requests == [] and result["ai_model"] is None and len(result["commitments"]) == 2


def test_nothing_is_written_while_the_model_is_reading(client, monkeypatch, session_factory):
    """SQLite allows one writer: a slow model must not hold the lock."""
    from sqlalchemy import text as sql

    answers = [promise("Demo", "deliver a Bangla product demo"), promise("Training", "train our staff")]
    probed = []

    class Probing(FakeOllama):
        def __call__(self, request):
            if request.url.path == "/api/chat":
                with session_factory() as other:
                    other.execute(sql("PRAGMA busy_timeout=200"))
                    other.execute(sql("UPDATE organizations SET name = name"))
                    other.commit()
                probed.append(True)
            return super().__call__(request)

    _use(monkeypatch, Probing(answers))
    assert _post(client)["ai_model"] == MODEL and probed
