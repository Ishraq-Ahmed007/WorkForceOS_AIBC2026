"""PromiseDesk tests: deterministic extraction, feasibility and the IMAP connector."""
from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.config import Settings
from app.modules.identity.models import Account
from app.modules.promisedesk import feasibility
from app.modules.promisedesk.extraction import extract
from app.modules.promisedesk.imap import parse_message
from tests.conftest import MANAGER, ORBIT, ctx_of

MESSAGE = "Can you deliver a Bangla product demo and train our staff by Thursday?"
THURSDAY = date(2026, 12, 17)
FRIDAY = date(2026, 12, 25)
AGENCY_SKILLS = ["Video Editing", "Training", "Script Writing", "Graphic Design"]


def _client(client, name="Riverstone Studio", email="hello@riverstone.example"):
    return client.post("/api/promisedesk/clients", headers=MANAGER,
                       json={"name": name, "contact_email": email}).json()


def test_extraction_finds_both_commitments_and_exact_source_words():
    skills = ["UI/UX Design", "Product Management", "Technical Writing"]
    found = extract(MESSAGE, skills, today=THURSDAY)
    assert [item.title for item in found] == ["Bangla product demo", "Staff training"]
    assert all(item.requested_date == THURSDAY for item in found)
    for item in found:
        assert MESSAGE[item.source_start:item.source_end] == item.source_phrase
    assert "UI/UX Design" in found[0].needed_skills
    assert "Technical Writing" in found[1].needed_skills


def _dates(message: str, today: date = FRIDAY) -> list[tuple[str, date | None]]:
    return [(c.title, c.requested_date) for c in extract(message, AGENCY_SKILLS, today=today)]


def test_each_commitment_keeps_its_own_date():
    assert _dates("Can you deliver the product demo by Thursday and train our staff by Sunday?") == [
        ("Product demo", date(2026, 12, 31)), ("Staff training", date(2026, 12, 27))]
    # one date for both: the demo borrows it and says so
    demo, training = extract(MESSAGE, AGENCY_SKILLS, today=FRIDAY)
    assert demo.requested_date == training.requested_date == date(2026, 12, 31)
    assert "rest of the sentence" in demo.explanation and "rest of the sentence" not in training.explanation


def test_a_date_is_not_borrowed_from_another_sentence():
    assert _dates("We need a new logo. Please send the report by Thursday.") == [
        ("New logo", None), ("Report", date(2026, 12, 31))]


def test_bangla_message_keeps_both_commitments():
    text = "বৃহস্পতিবারের মধ্যে প্রোডাক্ট ডেমো এবং স্টাফদের প্রশিক্ষণ দিতে পারবেন?"
    assert _dates(text) == [("Product demo", date(2026, 12, 31)), ("Staff training", date(2026, 12, 31))]


def test_calendar_dates_in_english_and_bangla():
    fifth = date(2027, 1, 5)  # said in December, so it means next year
    for text in ("Send the report by 5 January", "Send the report by January 5th, 2027", "Send the report by 2027-01-05",
                 "৫ জানুয়ারি এর মধ্যে প্রতিবেদন দিন", "৫ জানু\u09dfারির মধ্যে প্রতিবেদন দিন"):
        assert [d for _, d in _dates(text)] == [fifth], text
    assert _dates("Send the report by 31 February")[0][1] is None


def test_greetings_are_not_commitments_and_words_inside_words_do_not_match():
    text = "Hi, hope you are well, thanks for the call. Can you send the training plan by tomorrow?"
    assert _dates(text) == [("Staff training", date(2026, 12, 26))]
    assert _dates("👋🎉 আসসালামু আলাইকুম, বৃহস্পতিবারের মধ্যে ডেমো দিন") == [("Product demo", date(2026, 12, 31))]
    assert extract("We are happy to rebuild the constraint list", AGENCY_SKILLS, today=FRIDAY)[0].needed_skills == ()


@pytest.fixture
def agency(client, session_factory):
    """The sample agency's owner, logged in on their own client."""
    from app.main import app
    from app.modules.identity.passwords import hash_password

    with session_factory() as db:
        db.scalar(select(Account).where(Account.email == "tania@padma-creative.example")).password_hash = (
            hash_password("agency-pass-1"))
        db.commit()
    c = TestClient(app, base_url="http://localhost")
    assert c.post("/api/auth/login", json={"email": "tania@padma-creative.example",
                                           "password": "agency-pass-1"}).status_code == 200
    return c


def _thursday_request(agency) -> dict:
    created = agency.post("/api/promisedesk/clients", json={"name": "Riverstone"}).json()
    return agency.post("/api/promisedesk/requests", json={
        "client_id": created["id"], "body": MESSAGE, "subject": "Thursday request"}).json()


def test_working_days_are_counted_to_the_date(client, session_factory):
    """Weekly hours alone aren't enough: nobody has 8 free hours on the day a message arrives."""
    with session_factory() as db:
        ctx = ctx_of(db)
        skills = ["UI/UX Design"]
        assert feasibility.check(db, ctx, skills, 8, FRIDAY, today=FRIDAY).conflict_reason is not None
        ok = feasibility.check(db, ctx, skills, 8, date(2027, 1, 15), today=FRIDAY)
        assert ok.conflict_reason is None and ok.feasible_date == date(2027, 1, 15)
        unknown = feasibility.check(db, ctx, [], 8, date(2027, 1, 15), today=FRIDAY)
        assert unknown.feasible_date is None and "couldn't tell" in unknown.conflict_reason


def test_weekend_days_can_be_changed(client, session_factory, monkeypatch):
    thursday = date(2026, 12, 31)
    assert feasibility._add_working_days(thursday, 1) == date(2027, 1, 1)  # Friday
    monkeypatch.setattr(feasibility, "get_settings", lambda: Settings(weekend_days="friday,saturday"))
    assert feasibility._add_working_days(thursday, 1) == date(2027, 1, 3)  # Sunday
    with pytest.raises(ValueError):
        Settings(weekend_days="funday")


def test_thursday_message_shows_the_trainer_conflict(agency):
    """The proposal's example on the untouched sample agency: nothing is prepared by this test."""
    result = _thursday_request(agency)
    demo, training = result["commitments"]
    if date.today().weekday() == 3:
        pytest.skip("said on a Thursday, 'by Thursday' means today")
    thursday = date.fromisoformat(demo["requested_date"])
    assert demo["title"] == "Bangla product demo" and demo["needed_skills"] == ["Video Editing"]
    assert demo["feasible_date"] == str(thursday) and demo["conflict_reason"] is None
    assert training["title"] == "Staff training" and training["needed_skills"] == ["Training"]
    assert training["feasible_date"] == str(thursday + timedelta(days=1))
    assert "Nusrat Jahan has only" in training["conflict_reason"] and "Friday" in training["conflict_reason"]


def test_confirming_creates_one_project_and_a_task_per_promise(agency):
    result = _thursday_request(agency)
    demo, training = result["commitments"]
    received = date.fromisoformat(result["received_at"][:10])
    demo_day, training_day = received + timedelta(days=6), received + timedelta(days=7)
    before = len(agency.get("/api/projects").json())
    for item, day in ((demo, demo_day), (training, training_day)):
        done = agency.post(f"/api/promisedesk/commitments/{item['id']}/confirm", json={"agreed_date": str(day)})
        assert done.status_code == 200 and done.json()["status"] == "confirmed" and done.json()["task_id"]
    again = agency.post(f"/api/promisedesk/commitments/{demo['id']}/confirm", json={"agreed_date": str(demo_day)})
    assert again.status_code == 409

    assert len(agency.get("/api/projects").json()) == before + 1
    project_id = agency.get("/api/promisedesk/requests").json()[0]["project_id"]
    project = agency.get(f"/api/projects/{project_id}").json()
    assert project["title"] == "Riverstone: Thursday request"
    assert [(t["title"], t["due_date"][:10], t["assignee_id"]) for t in project["tasks"]] == [
        ("Bangla product demo", str(demo_day), None), ("Staff training", str(training_day), None)]
    top = [t["proposals"][0]["candidate_name"] for t in agency.get(f"/api/projects/{project_id}/proposals").json()["tasks"]]
    assert top == ["Rafi Hasan", "Nusrat Jahan"]
    audit = agency.get("/api/audit", params={"area": "promises"}).json()
    assert sum(e["action"] == "promise.date_agreed" for e in audit["entries"]) == 2


def test_a_date_before_the_message_is_refused_and_saves_nothing(agency):
    demo = _thursday_request(agency)["commitments"][0]
    before = len(agency.get("/api/tasks").json())
    refused = agency.post(f"/api/promisedesk/commitments/{demo['id']}/confirm", json={"agreed_date": "2020-01-01"})
    assert refused.status_code == 422 and "Nothing was saved" in refused.json()["detail"]
    assert next(c for c in agency.get("/api/promisedesk/commitments").json() if c["id"] == demo["id"])["status"] == "draft"
    assert len(agency.get("/api/tasks").json()) == before


def test_imap_sync_reads_injected_messages_once(client, monkeypatch):
    raw = (
        b"From: Ava Rahman <ava@riverstone.example>\r\n"
        b"To: team@agentaxis.example\r\n"
        b"Subject: Training date\r\n"
        b"Date: Thu, 17 Dec 2026 10:00:00 +0000\r\n"
        b"Message-ID: <synthetic-r3-promise-1@example>\r\n"
        b"Content-Type: text/plain; charset=utf-8\r\n\r\n"
        b"Please train our staff by Friday.\r\n"
    )
    message = parse_message(raw)
    assert message.body.strip() == "Please train our staff by Friday."
    assert message.author_email == "ava@riverstone.example"

    monkeypatch.setattr("app.modules.promisedesk.imap.fetch_recent",
                        lambda settings, since, limit, fetcher=None: [message, message])
    result = client.post("/api/promisedesk/imap/sync", headers=MANAGER)
    assert result.status_code == 200, result.text
    assert result.json() == {"fetched": 2, "created": 1, "duplicates": 1,
                             "clients_created": 1, "fallback_reason": None}
    clients = client.get("/api/promisedesk/clients", headers=MANAGER).json()
    assert any(c["contact_email"] == "ava@riverstone.example" for c in clients)
    requests = client.get("/api/promisedesk/requests", headers=MANAGER).json()
    assert len(requests) == 1 and requests[0]["source"] == "imap"
    assert requests[0]["author"] == "Ava Rahman"


def test_allowance_exhaustion_uses_rules_and_says_why(client, monkeypatch):
    from app.modules.plans.service import AllowanceResult

    monkeypatch.setattr("app.modules.promisedesk.service.try_consume_ai",
                        lambda db, org_id: AllowanceResult(False, "AI actions are used up; built-in rules were used."))
    new_client = _client(client)
    result = client.post("/api/promisedesk/requests", headers=MANAGER, json={
        "client_id": new_client["id"], "body": MESSAGE}).json()
    assert "used up" in result["fallback_reason"]
    assert all("used up" in c["fallback_reason"] for c in result["commitments"])


def test_promise_records_are_isolated_between_workspaces(client):
    new_client = _client(client)
    result = client.post("/api/promisedesk/requests", headers=MANAGER, json={
        "client_id": new_client["id"], "body": MESSAGE}).json()
    commitment_id = result["commitments"][0]["id"]
    later = str(date.today() + timedelta(days=7))
    assert client.get("/api/promisedesk/requests", headers=ORBIT).json() == []
    assert client.post(f"/api/promisedesk/commitments/{commitment_id}/confirm", headers=ORBIT,
                       json={"agreed_date": later}).status_code == 404
    assert client.post(f"/api/promisedesk/commitments/{commitment_id}/confirm", headers=MANAGER,
                       json={"agreed_date": later}).status_code == 200


def test_inbox_connector_is_off_until_configured(client, monkeypatch):
    monkeypatch.setattr("app.modules.promisedesk.service.get_settings",
                        lambda: SimpleNamespace(imap_enabled=False, imap_lookback_days=7, imap_limit=50))
    result = client.post("/api/promisedesk/imap/sync", headers=MANAGER)
    assert result.status_code == 409
    assert "isn't connected" in result.json()["detail"]
