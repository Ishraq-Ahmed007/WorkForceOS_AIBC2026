"""ChangeRelay: read a follow-up message, preview it, and move only what a person applies."""
import json
from datetime import date, timedelta

import httpx
import pytest

from app.modules.promisedesk import service
from app.modules.promisedesk.change_reading import Promise, answer_schema, check_answer, read_with_rules
from tests.conftest import MANAGER, ORBIT
from tests.test_local_ai import FakeOllama
from tests.test_matching_and_decisions import MESSAGE, login, promised  # noqa: F401  (login is a fixture)

SATURDAY = date(2026, 12, 26)
DEMO = Promise(1, "Bangla product demo", "deliver a Bangla product demo", date(2026, 12, 31))  # Thursday
TRAINING = Promise(2, "Staff training", "train our staff by Thursday", date(2027, 1, 1))  # Friday
BOTH = [DEMO, TRAINING]
SUNDAY = date(2027, 1, 3)


@pytest.mark.parametrize("text, expected", [
    ("Move only the training to Sunday.", {2: SUNDAY}),
    ("Can we move the training to Sunday and keep the demo on Thursday?", {2: SUNDAY}),
    ("Please move the training, not the demo, to Sunday", {2: SUNDAY}),
    ("The demo stays as planned. Training should move to 5 January.", {2: date(2027, 1, 5)}),
    ("Move the training from Friday to Sunday", {2: SUNDAY}),
    ("Move the training to Sunday instead of Friday", {2: SUNDAY}),
    ("We can't do Friday for the training. Can we do Sunday instead?", {2: SUNDAY}),
    ("Move the demo to Monday and the training to Tuesday", {1: date(2027, 1, 4), 2: date(2027, 1, 5)}),
    ("Please push everything by two days", {1: date(2027, 1, 2), 2: SUNDAY}),
    ("Delay the training by a week", {2: date(2027, 1, 8)}),
    ("Could the training be earlier, on Tuesday?", {2: date(2026, 12, 29)}),
    ("Can we postpone the training?", {2: None}),
    ("শুধু প্রশিক্ষণটা রবিবারে সরিয়ে দিন", {2: SUNDAY}),
    ("ডেমো একই থাকবে, প্রশিক্ষণ ৫ জানুয়ারি করুন", {2: date(2027, 1, 5)}),
    ("Keep the demo on Thursday and the training on Friday, thanks!", {}),
    ("Thanks, see you soon!", {}),
    ("The training takes two days, is that right?", {}),
])
def test_the_rules_read_client_changes(text, expected):
    found = read_with_rules(text, BOTH, SATURDAY)
    assert {c.commitment_id: c.new_date for c in found} == expected
    assert all(text[c.start:c.end] == c.quote for c in found)


def test_one_promise_needs_no_name():
    assert read_with_rules("Can we move it to Sunday?", [TRAINING], SATURDAY)[0].new_date == SUNDAY
    assert read_with_rules("Can we move it to Sunday?", BOTH, SATURDAY) == []  # which one? a person decides


def answer(*changes):
    return answer_schema(BOTH).model_validate({"changes": [dict(zip(("promise", "quote", "date_words"), c)) for c in changes]})


def test_a_models_answer_is_checked_and_code_works_out_the_date():
    text = "Our people are away on New Year's Day, so the session for the team has to be Sunday. The rest is perfect."
    found = check_answer(answer(("2", "the session for the team has to be Sunday", "Sunday")), text, BOTH, SATURDAY)
    assert [(c.commitment_id, c.new_date) for c in found] == [(2, SUNDAY)] and "first one after Friday 1 January" in found[0].note
    for bad in ([("2", "move it to Monday", "Monday")],  # invented words
                [("2", "the session for the team", "next month")],  # invented date words
                [("2", "the session for the team", "Sunday"), ("2", "has to be Sunday", "Sunday")]):
        with pytest.raises(ValueError):
            check_answer(answer(*bad), text, BOTH, SATURDAY)
    with pytest.raises(ValueError):  # says nothing moves although the message clearly asks
        check_answer(answer(), "Move only the training to Sunday", BOTH, SATURDAY)
    with pytest.raises(ValueError):  # a promise that doesn't exist
        answer(("3", "Sunday", "Sunday"))
    unclear = check_answer(answer(("2", "the training", "sometime next month")), "Move the training to sometime next month", BOTH, SATURDAY)
    assert unclear[0].new_date is None and "isn't an exact day" in unclear[0].note


# ------------------------------------------------------------- through the API
def _preview(c, request_id, body, status=201):
    res = c.post(f"/api/promisedesk/requests/{request_id}/changes", json={"body": body})
    assert res.status_code == status, res.text
    return res.json()


def _request(c) -> dict:
    return c.get("/api/promisedesk/requests").json()[0]


def test_only_the_training_moves(login):  # noqa: F811
    """The proposal's second example, end to end."""
    c = login("tania")
    project_id, _, dates = promised(c)
    request = _request(c)
    seen = _preview(c, request["id"], "Move only the training to Sunday")
    item = seen["items"][0]
    assert len(seen["items"]) == 1 and item["title"] == "Staff training" and item["old_date"] == str(dates["Staff training"])
    new = date.fromisoformat(item["new_date"])
    assert new.weekday() == 6 and new > dates["Staff training"] and item["works"] is True and "Nusrat Jahan" in item["check"]
    assert [(u["title"], u["agreed_date"]) for u in seen["unchanged"]] == [("Bangla product demo", str(dates["Bangla product demo"]))]
    # a preview moves nothing
    assert c.get(f"/api/projects/{project_id}").json()["tasks"][1]["due_date"][:10] == str(dates["Staff training"])

    done = c.post(f"/api/promisedesk/changes/{seen['id']}/apply", json={"items": [{"commitment_id": item["commitment_id"], "new_date": item["new_date"]}]})
    assert done.status_code == 200 and done.json()["status"] == "applied"
    demo, training = c.get(f"/api/projects/{project_id}").json()["tasks"]
    assert training["due_date"][:10] == str(new) and demo["due_date"][:10] == str(dates["Bangla product demo"])
    after = _request(c)
    assert [x["agreed_date"] for x in after["commitments"]] == [str(dates["Bangla product demo"]), str(new)]
    assert after["changes"][0]["status"] == "applied"
    again = c.post(f"/api/promisedesk/changes/{seen['id']}/apply", json={"items": [{"commitment_id": item["commitment_id"], "new_date": item["new_date"]}]})
    assert again.status_code == 409

    # "Why Sunday?" links to the client's message and to both date decisions
    why = c.get("/api/memory/decisions", params={"q": "why training Sunday"}).json()["results"][0]
    assert "due Sunday" in why["question"]
    assert [e["kind"] for e in why["events"]] == ["asked", "checked", "agreed", "change_asked", "changed"]
    assert why["events"][3]["quote"] == "Move only the training to Sunday"
    assert "agreed" in why["events"][2]["text"] and f"{dates['Staff training']:%A}" in why["events"][2]["text"]
    assert "moved it from" in why["answer"][-1] and "to Sunday" in why["answer"][-1]
    demo_story = c.get("/api/memory/decisions", params={"q": "demo"}).json()["results"][0]
    assert "changed" not in [e["kind"] for e in demo_story["events"]]


def test_a_person_can_correct_the_reading_or_reject_it(login):  # noqa: F811
    c = login("tania")
    _, _, dates = promised(c)
    request = _request(c)
    demo = request["commitments"][0]
    seen = _preview(c, request["id"], "Something came up, can we talk about the dates?")
    assert seen["items"] == [] and len(seen["unchanged"]) == 2
    day = str(dates["Bangla product demo"] + timedelta(days=3))
    done = c.post(f"/api/promisedesk/changes/{seen['id']}/apply", json={"items": [{"commitment_id": demo["id"], "new_date": day}]}).json()
    assert done["items"][0]["new_date"] == day and done["items"][0]["note"] == "a person chose this day"

    second = _preview(c, request["id"], "Move only the training to Sunday")
    third = _preview(c, request["id"], "Delay the training by a week")
    assert [x["id"] for x in _request(c)["changes"]] == [third["id"], seen["id"]]  # a new preview replaces the open one
    assert c.post(f"/api/promisedesk/changes/{second['id']}/apply", json={"items": [{"commitment_id": demo["id"], "new_date": day}]}).status_code == 409
    assert c.post(f"/api/promisedesk/changes/{third['id']}/reject").json()["status"] == "rejected"
    assert _request(c)["commitments"][1]["agreed_date"] == str(dates["Staff training"])
    training = c.get("/api/memory/decisions", params={"q": "training"}).json()["results"][0]
    assert training["events"][-1]["kind"] == "change_rejected" and "kept" in training["events"][-1]["text"]


@pytest.mark.parametrize("change, status", [
    (lambda i, d: [{"commitment_id": i, "new_date": "2020-01-01"}], 422),
    (lambda i, d: [{"commitment_id": i, "new_date": d}], 422),  # the same day
    (lambda i, d: [{"commitment_id": 999999, "new_date": "2030-01-01"}], 422),
    (lambda i, d: [{"commitment_id": i, "new_date": "2030-01-01"}] * 2, 422),
    (lambda i, d: [], 422),
    (lambda i, d: [{"commitment_id": i, "new_date": "2030-01-01"}, {"commitment_id": 999999, "new_date": "2030-01-01"}], 422),
])
def test_a_bad_change_saves_nothing_at_all(login, change, status):  # noqa: F811
    c = login("tania")
    project_id, _, _ = promised(c)
    request = _request(c)
    training = request["commitments"][1]
    seen = _preview(c, request["id"], "Move only the training to Sunday")
    before = c.get(f"/api/projects/{project_id}").json()["tasks"]
    res = c.post(f"/api/promisedesk/changes/{seen['id']}/apply", json={"items": change(training["id"], training["agreed_date"])})
    assert res.status_code == status, res.text
    assert c.get(f"/api/projects/{project_id}").json()["tasks"] == before and _request(c)["changes"][0]["status"] == "proposed"


def test_the_person_doing_the_work_is_checked_without_counting_it_twice(login):  # noqa: F811
    c = login("tania")
    project_id, tasks, _ = promised(c)
    people = {e["name"]: e for e in c.get("/api/employees").json()}
    c.post(f"/api/tasks/{tasks[0]['id']}/assign", json={"employee_id": people["Imran Hossain"]["id"]})
    demo = _request(c)["commitments"][0]
    far = str(date.today() + timedelta(days=60))
    check = c.get(f"/api/promisedesk/commitments/{demo['id']}/check", params={"day": far}).json()
    assert check["works"] is True and check["text"].startswith("Imran Hossain")
    alone = c.get(f"/api/promisedesk/commitments/{demo['id']}/check", params={"day": str(date.today() + timedelta(days=1))}).json()
    assert alone["works"] is False
    c.patch(f"/api/employees/{people['Imran Hossain']['id']}", json={"title": "Editor", "weekly_capacity_hours": 40, "availability": 0, "skills": []})
    assert "isn't available" in c.get(f"/api/promisedesk/commitments/{demo['id']}/check", params={"day": far}).json()["text"]


def test_finished_or_unagreed_work_cannot_move(login):  # noqa: F811
    c = login("tania")
    made = c.post("/api/promisedesk/clients", json={"name": "Early"}).json()
    draft = c.post("/api/promisedesk/requests", json={"client_id": made["id"], "body": MESSAGE}).json()
    assert "No date has been agreed yet" in _preview(c, draft["id"], "Move the training to Sunday", 409)["detail"]
    _, tasks, _ = promised(c)
    rafi = next(e for e in c.get("/api/employees").json() if e["name"] == "Rafi Hasan")
    task = tasks[0]["id"]
    for step, body in (("assign", {"employee_id": rafi["id"]}), ("start", {}), ("submit", {}), ("review", {"rating": 5, "outcome": "accepted"})):
        assert c.post(f"/api/tasks/{task}/{step}", json=body).status_code == 200
    seen = _preview(c, _request(c)["id"], "Please push everything by two days")
    assert [i["title"] for i in seen["items"]] == ["Staff training"]
    assert seen["unchanged"][0]["finished"] is True
    res = c.post(f"/api/promisedesk/changes/{seen['id']}/apply", json={"items": [{"commitment_id": seen["unchanged"][0]["commitment_id"], "new_date": "2030-01-01"}]})
    assert res.status_code == 409 and "already finished" in res.json()["detail"]


def test_the_ai_reads_the_change_and_the_rules_are_the_backup(client, monkeypatch):
    made = client.post("/api/promisedesk/clients", headers=MANAGER, json={"name": "Riverstone"}).json()
    request = client.post("/api/promisedesk/requests", headers=MANAGER, json={"client_id": made["id"], "body": MESSAGE}).json()
    for i in request["commitments"]:
        client.post(f"/api/promisedesk/commitments/{i['id']}/confirm", headers=MANAGER, json={"agreed_date": str(date.today() + timedelta(days=20))})
    text = "The session for our people has to be 5 March 2030. Call me on 01711000111."
    fake = FakeOllama(json.dumps({"changes": [{"promise": "2", "quote": "The session for our people has to be 5 March 2030", "date_words": "5 March 2030"}]}))
    monkeypatch.setattr(service, "get_ai_service", fake.service)
    url = f"/api/promisedesk/requests/{request['id']}/changes"
    seen = client.post(url, headers=MANAGER, json={"body": text}).json()
    assert seen["ai_model"] and [i["new_date"] for i in seen["items"]] == ["2030-03-05"]
    run = client.get("/api/agent/runs", headers=MANAGER).json()[0]
    assert run["playbook"] == "changerelay-read" and "session" not in json.dumps(run)
    monkeypatch.setattr(service, "get_ai_service", FakeOllama(httpx.ReadTimeout("slow")).service)
    slow = client.post(url, headers=MANAGER, json={"body": "Move only the training to 5 March 2030"}).json()
    assert slow["ai_model"] is None and "built-in rules" in slow["fallback_reason"] and slow["items"][0]["new_date"] == "2030-03-05"


def test_changes_stay_in_the_workspace_and_need_the_permission(client, login):  # noqa: F811
    c = login("tania")
    promised(c)
    request = _request(c)
    seen = _preview(c, request["id"], "Move only the training to Sunday")
    body = {"items": [{"commitment_id": seen["items"][0]["commitment_id"], "new_date": seen["items"][0]["new_date"]}]}
    for path, sent in ((f"requests/{request['id']}/changes", {"body": "Move it to Sunday"}), (f"changes/{seen['id']}/apply", body), (f"changes/{seen['id']}/reject", {})):
        assert client.post(f"/api/promisedesk/{path}", headers=ORBIT, json=sent).status_code == 404
        assert login("rafi").post(f"/api/promisedesk/{path}", json=sent).status_code == 403
