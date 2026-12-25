"""PromiseDesk tests: deterministic extraction, feasibility and the IMAP connector."""
from datetime import date
from types import SimpleNamespace

from sqlalchemy import select

from app.modules.employees.models import Employee, EmployeeSkill, Skill
from app.modules.promisedesk.extraction import extract
from app.modules.promisedesk.imap import parse_message
from app.modules.projects.models import Project
from app.modules.tasks.models import Task
from tests.conftest import MANAGER, ORBIT, ctx_of

MESSAGE = "Can you deliver a Bangla product demo and train our staff by Thursday?"
THURSDAY = date(2026, 12, 17)


def _client(client, name="Riverstone Studio", email="hello@riverstone.example"):
    return client.post("/api/promisedesk/clients", headers=MANAGER,
                       json={"name": name, "contact_email": email}).json()


def test_extraction_finds_both_commitments_and_exact_source_words():
    skills = ["UI/UX Design", "Product Management", "Technical Writing"]
    found = extract(MESSAGE, skills, today=THURSDAY)
    assert [item.title for item in found] == ["Bangla product demo", "staff training"]
    assert all(item.requested_date == THURSDAY for item in found)
    for item in found:
        assert MESSAGE[item.source_start:item.source_end] == item.source_phrase
    assert "UI/UX Design" in found[0].needed_skills
    assert "Technical Writing" in found[1].needed_skills


def test_thursday_message_shows_the_trainer_conflict(client, session_factory):
    with session_factory() as db:
        ctx = ctx_of(db)
        project = Project(org_id=ctx.org_id, title="PromiseDesk capacity fixture", description="",
                          status="active", created_by_user_id=ctx.user_id)
        db.add(project)
        db.flush()
        designer = Employee(org_id=ctx.org_id, name="Demo Designer", title="Designer",
                            availability=1.0, weekly_capacity_hours=40)
        db.add(designer)
        db.flush()
        for skill_name in ("UI/UX Design", "Product Management"):
            skill = db.scalar(select(Skill).where(Skill.org_id == ctx.org_id, Skill.name == skill_name))
            db.add(EmployeeSkill(org_id=ctx.org_id, employee_id=designer.id, skill_id=skill.id, level=5))
        for name, hours in (("Elena Petrova", 18), ("Kwame Mensah", 32), ("Mei Lin", 32)):
            emp = db.scalar(select(Employee).where(Employee.org_id == ctx.org_id, Employee.name == name))
            db.add(Task(org_id=ctx.org_id, project_id=project.id, title=f"Busy work for {name}",
                        description="", required_skills=[], estimated_hours=hours, priority="medium",
                        status="in_progress", assignee_id=emp.id))
        db.commit()

    new_client = _client(client)
    result = client.post("/api/promisedesk/requests", headers=MANAGER, json={
        "client_id": new_client["id"], "body": MESSAGE, "subject": "Thursday request",
        "author": "Riverstone", "received_at": "2026-12-17T10:00:00Z"}).json()
    demo, training = result["commitments"]
    assert demo["title"] == "Bangla product demo"
    assert demo["requested_date"] == str(THURSDAY)
    assert demo["feasible_date"] == str(THURSDAY)
    assert training["title"] == "staff training"
    assert training["feasible_date"] == "2026-12-18"
    assert "only" in training["conflict_reason"] and "2026-12-18" in training["conflict_reason"]

    agreed = client.post(f"/api/promisedesk/commitments/{training['id']}/confirm", headers=MANAGER,
                         json={"agreed_date": "2026-12-18"})
    assert agreed.status_code == 200
    assert agreed.json()["agreed_date"] == "2026-12-18"
    assert agreed.json()["status"] == "confirmed"
    audit = client.get("/api/audit", headers=MANAGER, params={"area": "promises"}).json()
    assert any(item["action"] == "promise.date_agreed" for item in audit["entries"])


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
    assert client.get("/api/promisedesk/requests", headers=ORBIT).json() == []
    assert client.post(f"/api/promisedesk/commitments/{commitment_id}/confirm", headers=ORBIT,
                       json={"agreed_date": "2026-12-18"}).status_code == 404
    assert client.post(f"/api/promisedesk/commitments/{commitment_id}/confirm", headers=MANAGER,
                       json={"agreed_date": "2026-12-18"}).status_code == 200


def test_inbox_connector_is_off_until_configured(client, monkeypatch):
    monkeypatch.setattr("app.modules.promisedesk.service.get_settings",
                        lambda: SimpleNamespace(imap_enabled=False, imap_lookback_days=7, imap_limit=50))
    result = client.post("/api/promisedesk/imap/sync", headers=MANAGER)
    assert result.status_code == 409
    assert "isn't connected" in result.json()["detail"]
