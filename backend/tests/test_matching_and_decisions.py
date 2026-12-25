"""Similar work, lessons beside a task, editing a work profile, and "why this date?"."""
from datetime import date, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app.modules.allocation import engine
from app.modules.identity.models import Account
from tests.conftest import EMPLOYEE, MANAGER, ORBIT

MESSAGE = "Can you deliver a Bangla product demo and train our staff by Thursday?"


@pytest.fixture
def login(client, session_factory):
    """Log a sample agency person in on their own client."""
    from app.main import app
    from app.modules.identity.passwords import hash_password

    def go(handle: str) -> TestClient:
        email = f"{handle}@padma-creative.example"
        with session_factory() as db:
            db.scalar(select(Account).where(Account.email == email)).password_hash = hash_password("agency-pass-1")
            db.commit()
        c = TestClient(app, base_url="http://localhost")
        assert c.post("/api/auth/login", json={"email": email, "password": "agency-pass-1"}).status_code == 200
        return c
    return go


def promised(c) -> tuple[int, list[dict], dict[str, date]]:
    """Confirm both promises of the Thursday message; returns (project id, tasks, agreed dates)."""
    made = c.post("/api/promisedesk/clients", json={"name": "Riverstone"}).json()
    request = c.post("/api/promisedesk/requests", json={"client_id": made["id"], "body": MESSAGE}).json()
    dates = {}
    for i, item in enumerate(request["commitments"]):
        dates[item["title"]] = date.fromisoformat(request["received_at"][:10]) + timedelta(days=20 + i)
        done = c.post(f"/api/promisedesk/commitments/{item['id']}/confirm", json={"agreed_date": str(dates[item["title"]])})
        assert done.status_code == 200, done.text
    project_id = c.get("/api/promisedesk/requests").json()[0]["project_id"]
    return project_id, c.get(f"/api/projects/{project_id}").json()["tasks"], dates


def test_suggestions_show_similar_accepted_work_and_lessons(login):
    c = login("tania")
    project_id, _, _ = promised(c)
    demo, training = c.get(f"/api/projects/{project_id}/proposals").json()["tasks"]
    rafi, imran = demo["proposals"]
    assert [w["title"] for w in rafi["similar_work"]] == ["Edit the launch video"]
    assert rafi["similar_work"][0]["skills"] == ["Video Editing"] and rafi["similar_work"][0]["project_title"] == "Eid campaign videos"
    assert [w["title"] for w in imran["similar_work"]] == ["Subtitle the launch video"]
    assert [(x["task_title"], x["takeaway"][:26]) for x in demo["lessons"]] == [("Edit the launch video", "Record the Bangla voice-ov")]
    assert training["lessons"][0]["task_title"] == "Train the reception team"
    assert "rating" not in str(demo)


def test_archived_lessons_are_not_shown_beside_tasks(login):
    c = login("tania")
    project_id, _, _ = promised(c)
    lesson = c.get(f"/api/projects/{project_id}/proposals").json()["tasks"][0]["lessons"][0]
    c.post(f"/api/memory/{lesson['id']}/archive", json={"reason": "out of date"})
    assert c.get(f"/api/projects/{project_id}/proposals").json()["tasks"][0]["lessons"] == []


def test_score_difference_matches_the_scores_shown():
    people = [engine.Candidate(id=i, name=n, skills={"video editing": lvl}, availability=1.0, capacity_hours=40, open_hours=h)
              for i, n, lvl, h in ((1, "Rafi", 5, 6), (2, "Imran", 3, 12))]
    first, second = engine.allocate([engine.TaskNeed(1, "Demo", ["Video Editing"], 8, "medium")], people)[0].ranked
    shown = f"{round(first.score, 2) - round(second.score, 2):.2f} below"
    assert shown in second.explanation


# ------------------------------------------------------------- work profile
PROFILE = {"title": "Trainer", "weekly_capacity_hours": 30, "availability": 0.8,
           "skills": [{"name": "Training", "level": 4}, {"name": "video  editing", "level": 2}]}


def test_a_new_workspace_can_add_skills_and_then_gets_suggestions(login):
    c = login("rafi")  # any account can own a workspace of their own
    assert c.post("/api/workspaces", json={"name": "New Studio"}).status_code == 201
    me = c.get("/api/employees").json()[0]
    saved = c.patch(f"/api/employees/{me['id']}", json=PROFILE)
    assert saved.status_code == 200, saved.text
    assert {(s["name"], s["level"]) for s in saved.json()["skills"]} == {("Training", 4), ("video editing", 2)}
    assert (saved.json()["weekly_capacity_hours"], saved.json()["availability"]) == (30, 0.8)
    # the skill keeps the name it was first given, whatever case is typed later
    c.patch(f"/api/employees/{me['id']}", json={**PROFILE, "skills": [{"name": "TRAINING", "level": 5}]})
    assert "Training" in c.get("/api/organization").json()["skills"] and "TRAINING" not in c.get("/api/organization").json()["skills"]
    project_id, _, _ = promised(c)
    training = c.get(f"/api/projects/{project_id}/proposals").json()["tasks"][1]
    assert training["required_skills"] == ["Training"] and training["proposals"][0]["candidate_id"] == me["id"]
    entries = c.get("/api/audit", params={"area": "workspace"}).json()["entries"]
    assert any("updated the work profile of" in e["description"] for e in entries)


@pytest.mark.parametrize("change", [
    {"weekly_capacity_hours": 0}, {"availability": 1.5}, {"title": ""}, {"org_id": 2},
    {"skills": [{"name": "Training", "level": 6}]},
    {"skills": [{"name": "Training", "level": 3}, {"name": "training", "level": 4}]},
])
def test_bad_profiles_are_refused(client, change):
    person = client.get("/api/employees", headers=MANAGER).json()[0]
    res = client.patch(f"/api/employees/{person['id']}", headers=MANAGER, json={**PROFILE, **change})
    assert res.status_code == 422
    assert client.get(f"/api/employees/{person['id']}", headers=MANAGER).json()["title"] == person["title"]


# ---------------------------------------------------------------- decisions
def test_why_this_date_is_answered_from_the_records(login):
    c = login("tania")
    project_id, tasks, dates = promised(c)
    result = c.get("/api/memory/decisions", params={"project_id": project_id}).json()
    assert result["total"] == 2
    training = next(d for d in result["results"] if "training" in d["question"])
    agreed = dates["Staff training"]
    assert training["question"] == f"Why is Staff training due {agreed:%A} {agreed.day} {agreed:%B %Y}?"
    assert training["answer"][0].startswith("Riverstone asked for Thursday")
    if date.today().weekday() != 3:
        assert "Nusrat Jahan has only" in training["answer"][1]
    assert training["answer"][-1].startswith("Tania Rahman agreed")
    assert training["events"][0]["quote"].startswith("train our staff")
    assert [e["kind"] for e in training["events"]] == ["asked", "checked", "agreed"]


def test_the_story_follows_the_work_without_private_details(login):
    c = login("tania")
    project_id, tasks, _ = promised(c)
    demo = tasks[0]
    rafi = next(e for e in c.get("/api/employees").json() if e["name"] == "Rafi Hasan")
    c.post(f"/api/tasks/{demo['id']}/assign", json={"employee_id": rafi["id"], "reason": "secret reason"})
    c.post(f"/api/tasks/{demo['id']}/start", json={})
    c.post(f"/api/tasks/{demo['id']}/submit", json={"note": "private note"})
    c.post(f"/api/tasks/{demo['id']}/review", json={"rating": 2, "outcome": "rework", "comment": "private comment"})
    c.post(f"/api/tasks/{demo['id']}/submit", json={})
    c.post(f"/api/tasks/{demo['id']}/review", json={"rating": 5, "outcome": "accepted", "lesson": "Book the studio early."})
    res = c.get("/api/memory/decisions", params={"q": "why bangla demo"})
    story = res.json()["results"][0]
    assert [e["kind"] for e in story["events"]] == [
        "asked", "checked", "agreed", "assigned", "started", "submitted", "sent_back", "submitted", "accepted", "lesson"]
    assert story["events"][-1]["link"].startswith("/memory?lesson=") and "Rafi Hasan" in story["events"][3]["text"]
    assert not any(word in res.text for word in ("private comment", "private note", "secret reason", "rating"))


def test_declined_promises_and_questions_without_an_answer(login):
    c = login("tania")
    made = c.post("/api/promisedesk/clients", json={"name": "Riverstone"}).json()
    request = c.post("/api/promisedesk/requests", json={"client_id": made["id"], "body": MESSAGE}).json()
    assert c.get("/api/memory/decisions").json()["message"] == "No dates have been agreed yet."
    c.post(f"/api/promisedesk/commitments/{request['commitments'][1]['id']}/decline", json={"reason": "No trainer this month"})
    found = c.get("/api/memory/decisions", params={"q": "training declined"}).json()["results"][0]
    assert found["question"] == "Why was Staff training declined?" and "No trainer this month" in found["answer"][-1]
    assert found["events"][-1]["text"] == "Tania Rahman declined it."
    assert "No decisions match" in c.get("/api/memory/decisions", params={"q": "spaceship"}).json()["message"]
    assert "no searchable words" in c.get("/api/memory/decisions", params={"q": "why?"}).json()["message"]


def test_decisions_need_the_promises_permission_and_stay_in_the_workspace(client, login):
    project_id, _, _ = promised(login("tania"))
    assert login("rafi").get("/api/memory/decisions").status_code == 403
    assert client.get("/api/memory/decisions", headers=EMPLOYEE).status_code == 403
    for headers in (MANAGER, ORBIT):
        assert client.get("/api/memory/decisions", headers=headers, params={"project_id": project_id}).json()["results"] == []


def test_memory_can_be_searched_in_bangla(login):
    c = login("tania")
    _, tasks, _ = promised(c)
    rafi = next(e for e in c.get("/api/employees").json() if e["name"] == "Rafi Hasan")
    task = tasks[0]["id"]
    c.post(f"/api/tasks/{task}/assign", json={"employee_id": rafi["id"]})
    c.post(f"/api/tasks/{task}/start", json={})
    c.post(f"/api/tasks/{task}/submit", json={})
    c.post(f"/api/tasks/{task}/review", json={"rating": 5, "outcome": "accepted", "lesson": "আগে ভয়েসওভার রেকর্ড করুন"})
    found = c.get("/api/memory", params={"q": "ভয়েসওভার"}).json()
    assert found["total"] == 1 and found["results"][0]["task_id"] == task
