"""Accounts, workspaces, invite keys, roles, members, plans and licences (AgentAxis P1/P2).

Each person gets their own TestClient, so each has their own login cookie,
like separate browsers.
"""
import warnings
from datetime import timedelta

import pytest
from sqlalchemy import func, select

from app.db import utcnow
from app.modules.audit.models import AuditLog
from app.modules.plans.models import Subscription
from app.modules.plans.service import issue_licence
from app.modules.workspaces.models import Invite
from tests.conftest import EMPLOYEE, MANAGER, ORBIT

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from fastapi.testclient import TestClient

PASSWORD = "correct-horse-7"
GOAL = "Build a customer feedback portal with login and analytics"


@pytest.fixture
def browser(client):
    """Make a fresh 'browser' (own cookie jar) that shares the test database."""
    from app.main import app

    def make() -> TestClient:
        return TestClient(app)
    return make


def signup(browser, email: str, name: str = "Test Person") -> TestClient:
    b = browser()
    res = b.post("/api/auth/register", json={"email": email, "password": PASSWORD, "name": name})
    assert res.status_code == 201, res.text
    return b


def make_workspace(browser, email="owner@agency.example", name="Dhaka Pixel Studio") -> TestClient:
    b = signup(browser, email, "Nadia Rahman")
    res = b.post("/api/workspaces", json={"name": name, "title": "Founder"})
    assert res.status_code == 201, res.text
    return b


def invite(b: TestClient, **body) -> dict:
    res = b.post("/api/invites", json=body)
    assert res.status_code == 201, res.text
    return res.json()


def licence(session_factory, plan="pro", months=1) -> str:
    with session_factory() as db:
        _, code = issue_licence(db, plan, months)
        db.commit()
    return code


# ------------------------------------------------------------------ accounts
def test_sign_up_logs_in_with_a_cookie_and_starts_without_a_workspace(browser):
    b = signup(browser, "Rafi@Example.com", "Rafi Ahmed")
    assert "axs_session" in b.cookies
    me = b.get("/api/auth/me").json()
    assert me["account"] == {"id": me["account"]["id"], "email": "rafi@example.com", "name": "Rafi Ahmed"}
    assert me["workspaces"] == [] and me["active_workspace_id"] is None
    res = b.get("/api/me")
    assert res.status_code == 403 and "workspace" in res.json()["detail"].lower()


@pytest.mark.parametrize("body, message", [
    ({"email": "not-an-email", "password": PASSWORD, "name": "X"}, "valid email"),
    ({"email": "a@example.com", "password": "short", "name": "X"}, "at least 8"),
    ({"email": "a@example.com", "password": "aaaaaaaaaa", "name": "X"}, "too easy"),
    ({"email": "a@example.com", "password": PASSWORD, "name": "  "}, "your name"),
])
def test_sign_up_refuses_bad_input(browser, body, message):
    res = browser().post("/api/auth/register", json=body)
    assert res.status_code == 422 and message in res.json()["detail"]


def test_one_account_per_email_and_passwords_are_hashed(browser, session_factory):
    signup(browser, "dup@example.com")
    res = browser().post("/api/auth/register", json={"email": "DUP@example.com", "password": PASSWORD, "name": "X"})
    assert res.status_code == 422 and "already exists" in res.json()["detail"]
    from app.modules.identity.models import Account

    with session_factory() as db:
        stored = db.scalar(select(Account.password_hash).where(Account.email == "dup@example.com"))
    assert stored.startswith("scrypt$") and PASSWORD not in stored


def test_log_in_and_out(browser):
    signup(browser, "login@example.com")
    b = browser()
    assert b.post("/api/auth/login", json={"email": "login@example.com", "password": "wrong-pass"}).status_code == 401
    assert b.post("/api/auth/login", json={"email": "nobody@example.com", "password": PASSWORD}).status_code == 401
    assert b.post("/api/auth/login", json={"email": "LOGIN@example.com", "password": PASSWORD}).status_code == 200
    assert b.get("/api/auth/me").status_code == 200
    token = b.cookies["axs_session"]
    assert b.post("/api/auth/logout").status_code == 204
    # the old token stops working everywhere, even if someone kept a copy
    assert browser().get("/api/auth/me", headers={"Authorization": f"Bearer {token}"}).status_code == 401


def test_repeated_wrong_passwords_are_slowed_down(browser):
    signup(browser, "brute@example.com")
    b = browser()
    for _ in range(10):
        assert b.post("/api/auth/login", json={"email": "brute@example.com", "password": "guess-1234"}).status_code == 401
    res = b.post("/api/auth/login", json={"email": "brute@example.com", "password": PASSWORD})
    assert res.status_code == 429  # even the right password waits now


def test_changing_the_password_logs_out_other_sessions(browser):
    first = signup(browser, "change@example.com")
    second = browser()
    second.post("/api/auth/login", json={"email": "change@example.com", "password": PASSWORD})
    res = first.post("/api/auth/password", json={"current_password": "nope-nope-1", "new_password": "new-password-9"})
    assert res.status_code == 422
    assert first.post("/api/auth/password", json={"current_password": PASSWORD,
                                                  "new_password": "new-password-9"}).status_code == 204
    assert first.get("/api/auth/me").status_code == 200
    assert second.get("/api/auth/me").status_code == 401
    assert browser().post("/api/auth/login", json={"email": "change@example.com",
                                                   "password": "new-password-9"}).status_code == 200


# ---------------------------------------------------------------- workspaces
def test_creating_a_workspace_makes_you_its_owner(browser, session_factory):
    b = make_workspace(browser)
    me = b.get("/api/me").json()
    assert me["organization"]["name"] == "Dhaka Pixel Studio"
    assert me["user"]["is_owner"] and "billing.manage" in me["user"]["permissions"]
    assert me["plan"]["key"] == "free"
    assert [r["name"] for r in b.get("/api/roles").json()] == ["Admin", "Manager", "Member"]
    members = b.get("/api/members").json()
    assert len(members) == 1 and members[0]["title"] == "Founder" and members[0]["email"] == "owner@agency.example"
    assert len(b.get("/api/agents").json()) == 4  # starter AI agents
    assert b.get("/api/employees").json()[0]["name"] == "Nadia Rahman"
    with session_factory() as db:
        assert db.scalar(select(func.count()).select_from(AuditLog).where(AuditLog.action == "workspace.created")) == 1


def test_workspace_names_are_checked(browser):
    b = signup(browser, "x@example.com")
    assert b.post("/api/workspaces", json={"name": "A"}).status_code == 422
    assert b.post("/api/workspaces", json={"name": "Good name", "org_id": 1}).status_code == 422


def test_rename_needs_permission(browser, client):
    b = make_workspace(browser)
    assert b.patch("/api/workspace", json={"name": "Pixel Studio BD"}).json()["name"] == "Pixel Studio BD"
    assert client.patch("/api/workspace", headers=EMPLOYEE, json={"name": "Hacked"}).status_code == 403


# ------------------------------------------------------------------- invites
def test_an_invite_key_lets_one_person_join(browser, session_factory):
    owner = make_workspace(browser)
    created = invite(owner, note="for Rafi, video editor", title="Video Editor")
    code = created["code"]
    assert code.startswith("AXS-") and len(code) == 23 and created["hint"] == code[-4:]
    listed = owner.get("/api/invites").json()
    assert "code" not in listed[0] and listed[0]["state"] == "active"
    with session_factory() as db:
        assert code not in str(db.scalar(select(Invite.code_hash)))  # only a hash is stored

    rafi = signup(browser, "rafi@example.com", "Rafi Ahmed")
    joined = rafi.post("/api/workspaces/join", json={"code": code.lower().replace("-", " ")})
    assert joined.status_code == 200, joined.text
    me = rafi.get("/api/me").json()
    assert me["organization"]["name"] == "Dhaka Pixel Studio" and me["user"]["permissions"] == []
    rafi_member = next(m for m in owner.get("/api/members").json() if m["name"] == "Rafi Ahmed")
    assert rafi_member["title"] == "Video Editor" and [r["name"] for r in rafi_member["roles"]] == ["Member"]

    other = signup(browser, "late@example.com")
    assert other.post("/api/workspaces/join", json={"code": code}).status_code == 404  # used up
    assert owner.get("/api/invites").json()[0]["state"] == "used"
    assert rafi.post("/api/workspaces/join", json={"code": invite(owner)["code"]}).status_code == 409  # already in


def test_expired_and_revoked_keys_dont_work(browser, session_factory):
    owner = make_workspace(browser)
    expired, revoked = invite(owner), invite(owner)
    with session_factory() as db:
        db.get(Invite, expired["id"]).expires_at = utcnow() - timedelta(minutes=1)
        db.commit()
    assert owner.post(f"/api/invites/{revoked['id']}/revoke").json()["state"] == "revoked"
    joiner = signup(browser, "j@example.com")
    for code in (expired["code"], revoked["code"], "AXS-2222-3333-4444-5555", "nonsense"):
        assert joiner.post("/api/workspaces/join", json={"code": code}).status_code == 404


def test_a_key_can_be_for_an_existing_work_profile(client, browser):
    priya = next(e for e in client.get("/api/employees", headers=MANAGER).json() if e["name"] == "Priya Sharma")
    res = client.post("/api/invites", headers=MANAGER, json={"employee_id": priya["id"], "note": "Priya"})
    assert res.status_code == 201
    b = signup(browser, "priya@example.com", "Priya S.")
    assert b.post("/api/workspaces/join", json={"code": res.json()["code"]}).status_code == 200
    assert b.get("/api/me").json()["user"]["employee_id"] == priya["id"]  # her skills and history come along
    again = client.post("/api/invites", headers=MANAGER, json={"employee_id": priya["id"]})
    assert again.status_code == 409


def test_invites_cant_hand_out_permissions_the_creator_lacks(client, browser):
    roles = {r["name"]: r["id"] for r in client.get("/api/roles", headers=MANAGER).json()}
    # Aisha becomes a Manager: she may invite people, but not as Admins
    aisha_id = next(m["id"] for m in client.get("/api/members", headers=MANAGER).json() if m["name"] == "Aisha Okonkwo")
    client.post(f"/api/members/{aisha_id}/roles", headers=MANAGER, json={"role_ids": [roles["Manager"]]})
    assert client.post("/api/invites", headers=EMPLOYEE, json={"role_ids": [roles["Admin"]]}).status_code == 403
    assert client.post("/api/invites", headers=EMPLOYEE, json={"role_ids": [roles["Manager"]]}).status_code == 201


# ------------------------------------------------------- members and roles
def test_roles_give_permissions(client):
    assert client.post("/api/projects", headers=EMPLOYEE, json={"goal_text": GOAL}).status_code == 403
    roles = {r["name"]: r["id"] for r in client.get("/api/roles", headers=MANAGER).json()}
    aisha_id = next(m["id"] for m in client.get("/api/members", headers=MANAGER).json() if m["name"] == "Aisha Okonkwo")
    res = client.post(f"/api/members/{aisha_id}/roles", headers=MANAGER, json={"role_ids": [roles["Manager"]]})
    assert [r["name"] for r in res.json()["roles"]] == ["Manager"]
    assert client.post("/api/projects", headers=EMPLOYEE, json={"goal_text": GOAL}).status_code == 201
    assert client.get("/api/audit", headers=EMPLOYEE).status_code == 200
    assert client.patch("/api/workspace", headers=EMPLOYEE, json={"name": "No"}).status_code == 403  # not in Manager


def test_members_without_member_permissions_dont_see_emails(client):
    members = client.get("/api/members", headers=EMPLOYEE).json()
    assert all(m["email"] is None for m in members)
    assert any(m["email"] for m in client.get("/api/members", headers=MANAGER).json())


def test_owner_is_protected_and_managers_cant_touch_admins(client, browser):
    members = {m["name"]: m["id"] for m in client.get("/api/members", headers=MANAGER).json()}
    roles = {r["name"]: r["id"] for r in client.get("/api/roles", headers=MANAGER).json()}
    assert client.post(f"/api/members/{members['Elena Petrova']}/remove", headers=MANAGER).status_code == 409  # self
    # a second person who is an Admin
    code = client.post("/api/invites", headers=MANAGER, json={"role_ids": [roles["Admin"]]}).json()["code"]
    admin = signup(browser, "admin@example.com", "Ali Admin")
    admin.post("/api/workspaces/join", json={"code": code})
    assert admin.post(f"/api/members/{members['Elena Petrova']}/remove").status_code == 403  # the owner
    # Aisha as Manager has members.manage? No: Manager can't manage members at all
    client.post(f"/api/members/{members['Aisha Okonkwo']}/roles", headers=MANAGER, json={"role_ids": [roles["Manager"]]})
    admin_id = next(m["id"] for m in client.get("/api/members", headers=MANAGER).json() if m["name"] == "Ali Admin")
    assert client.post(f"/api/members/{admin_id}/remove", headers=EMPLOYEE).status_code == 403
    # a custom role with members.manage only still can't remove an Admin (who holds more)
    hr = client.post("/api/roles", headers=MANAGER, json={"name": "HR", "permissions": ["members.manage"]}).json()
    client.post(f"/api/members/{members['Aisha Okonkwo']}/roles", headers=MANAGER, json={"role_ids": [hr["id"]]})
    res = client.post(f"/api/members/{admin_id}/remove", headers=EMPLOYEE)
    assert res.status_code == 403 and "permissions you don't have" in res.json()["detail"]
    # ...and can't make herself an Admin
    assert client.post(f"/api/members/{members['Aisha Okonkwo']}/roles", headers=EMPLOYEE,
                       json={"role_ids": [roles["Admin"]]}).status_code == 403


def test_a_removed_member_loses_access_at_once(client, browser):
    members = {m["name"]: m["id"] for m in client.get("/api/members", headers=MANAGER).json()}
    assert client.post(f"/api/members/{members['Aisha Okonkwo']}/remove", headers=MANAGER).status_code == 204
    assert client.get("/api/dashboard", headers=EMPLOYEE).status_code == 403
    assert client.get("/api/auth/me", headers=EMPLOYEE).json()["workspaces"] == []
    assert all(m["name"] != "Aisha Okonkwo" for m in client.get("/api/members", headers=MANAGER).json())
    # she can come back with a new key, keeping her work profile
    code = client.post("/api/invites", headers=MANAGER, json={}).json()["code"]
    res = client.post("/api/workspaces/join", headers=EMPLOYEE, json={"code": code})
    assert res.status_code == 200
    assert client.get("/api/me", headers=EMPLOYEE).json()["user"]["employee_id"] is not None


def test_leaving_a_workspace(client):
    assert client.post("/api/workspace/leave", headers=MANAGER).status_code == 409  # the owner stays
    assert client.post("/api/workspace/leave", headers=EMPLOYEE).status_code == 204
    assert client.get("/api/me", headers=EMPLOYEE).status_code == 403


def test_switching_between_workspaces(browser, client):
    b = make_workspace(browser)
    nova_code = client.post("/api/invites", headers=MANAGER, json={}).json()["code"]
    b.post("/api/workspaces/join", json={"code": nova_code})
    session = b.get("/api/auth/me").json()
    assert {w["name"] for w in session["workspaces"]} == {"Dhaka Pixel Studio", "Nova Software Inc."}
    assert b.get("/api/me").json()["organization"]["name"] == "Nova Software Inc."
    own = next(w["id"] for w in session["workspaces"] if w["name"] == "Dhaka Pixel Studio")
    b.post(f"/api/workspaces/{own}/switch")
    assert b.get("/api/me").json()["organization"]["name"] == "Dhaka Pixel Studio"
    orbit_id = client.get("/api/me", headers=ORBIT).json()["organization"]["id"]
    assert b.post(f"/api/workspaces/{orbit_id}/switch").status_code == 404  # not a member


def test_custom_roles_need_a_paid_plan_and_follow_the_rules(browser, session_factory):
    owner = make_workspace(browser)
    res = owner.post("/api/roles", json={"name": "Editors", "permissions": ["tasks.review"]})
    assert res.status_code == 402 and "Free plan" in res.json()["detail"]
    manager_role = next(r for r in owner.get("/api/roles").json() if r["name"] == "Manager")
    assert owner.delete(f"/api/roles/{manager_role['id']}").status_code == 402  # couldn't be recreated on Free
    owner.post("/api/plan/redeem", json={"code": licence(session_factory)})
    role = owner.post("/api/roles", json={"name": "Editors", "color": "#0f766e", "permissions": ["tasks.review"]})
    assert role.status_code == 201
    assert owner.post("/api/roles", json={"name": "editors"}).status_code == 409  # names are unique
    assert owner.post("/api/roles", json={"name": "Bad", "permissions": ["root"]}).status_code == 422
    renamed = owner.patch(f"/api/roles/{role.json()['id']}", json={"name": "Video team"})
    assert renamed.json()["name"] == "Video team"
    default = next(r for r in owner.get("/api/roles").json() if r["is_default"])
    assert owner.delete(f"/api/roles/{default['id']}").status_code == 409
    assert owner.delete(f"/api/roles/{role.json()['id']}").status_code == 204


# --------------------------------------------------------------------- plans
def test_the_free_plan_limits_members(browser):
    owner = make_workspace(browser)
    codes = [invite(owner)["code"] for _ in range(4)]
    for i, code in enumerate(codes):
        assert signup(browser, f"m{i}@example.com").post("/api/workspaces/join", json={"code": code}).status_code == 200
    res = owner.post("/api/invites", json={})
    assert res.status_code == 402 and "5 members" in res.json()["detail"]
    plan = owner.get("/api/plan").json()
    assert next(u for u in plan["usage"] if u["key"] == "members") == {
        "key": "members", "label": "Members", "used": 5, "limit": 5}


def test_a_key_made_before_the_plan_filled_up_still_respects_the_limit(browser):
    owner = make_workspace(browser)
    codes = [invite(owner)["code"] for _ in range(5)]
    for i, code in enumerate(codes[:4]):
        signup(browser, f"n{i}@example.com").post("/api/workspaces/join", json={"code": code})
    res = signup(browser, "sixth@example.com").post("/api/workspaces/join", json={"code": codes[4]})
    assert res.status_code == 402
    assert owner.get("/api/invites").json()[0]["uses"] == 0  # the key wasn't used up by the refusal


def test_the_free_plan_limits_active_projects(browser):
    owner = make_workspace(browser)
    for _ in range(2):
        assert owner.post("/api/projects", json={"goal_text": GOAL}).status_code == 201
    res = owner.post("/api/projects", json={"goal_text": GOAL})
    assert res.status_code == 402 and "2 active projects" in res.json()["detail"]


def test_licence_codes_upgrade_once_and_extend(browser, session_factory):
    owner = make_workspace(browser)
    code = licence(session_factory, "pro", 1)
    res = owner.post("/api/plan/redeem", json={"code": code})
    assert res.status_code == 200 and res.json()["plan"]["key"] == "pro"
    first_end = res.json()["period_end"]
    assert owner.post("/api/plan/redeem", json={"code": code}).status_code == 404  # used once only
    second = owner.post("/api/plan/redeem", json={"code": licence(session_factory, "pro", 2)}).json()
    assert second["period_end"] > first_end  # added on top
    assert owner.post("/api/plan/redeem", json={"code": "LIC-2222-2222-2222-2222"}).status_code == 404


def test_an_expired_plan_acts_as_free_but_keeps_data(browser, session_factory):
    owner = make_workspace(browser)
    owner.post("/api/plan/redeem", json={"code": licence(session_factory)})
    for _ in range(3):
        assert owner.post("/api/projects", json={"goal_text": GOAL}).status_code == 201
    with session_factory() as db:
        db.scalar(select(Subscription).where(Subscription.plan == "pro")).period_end = utcnow() - timedelta(days=1)
        db.commit()
    plan = owner.get("/api/plan").json()
    assert plan["expired"] and plan["plan"]["key"] == "free" and plan["subscribed_plan"] == "pro"
    assert len(owner.get("/api/projects").json()) == 3  # nothing is deleted
    assert owner.post("/api/projects", json={"goal_text": GOAL}).status_code == 402


def test_only_billing_managers_redeem(client, session_factory):
    assert client.post("/api/plan/redeem", headers=EMPLOYEE, json={"code": licence(session_factory)}).status_code == 403


def test_monthly_allowances_are_atomic(session_factory, client):
    from fastapi import HTTPException

    from app.modules.plans.service import consume, usage

    with session_factory() as db:
        orbit_id = db.scalar(select(Subscription.org_id).where(Subscription.plan == "free"))
        for _ in range(3):
            consume(db, orbit_id, "handovers_per_month")
        with pytest.raises(HTTPException) as exc:
            consume(db, orbit_id, "handovers_per_month")
        assert exc.value.status_code == 402
        assert usage(db, orbit_id, "handovers_per_month") == 3


def test_licence_command_line(session_factory, capsys):
    from app.modules.plans.licences import main

    assert main(["issue", "--plan", "pro", "--months", "2", "--count", "2", "--note", "Pixel"],
                session_factory=session_factory) == 0
    out = capsys.readouterr().out
    assert out.count("LIC-") == 2
    assert main(["issue", "--plan", "free"], session_factory=session_factory) == 2
    assert main(["list"], session_factory=session_factory) == 0
    assert "not used yet" in capsys.readouterr().out


def test_sample_accounts_can_log_in_only_with_a_sample_password(session_factory, browser):
    from app.seed import main

    b = browser()
    assert b.post("/api/auth/login", json={"email": "elena@nova-software.example",
                                           "password": "sample-pass-1"}).status_code == 401
    assert main(["--sample-password", "sample-pass-1"], session_factory=session_factory) == 0
    res = b.post("/api/auth/login", json={"email": "elena@nova-software.example", "password": "sample-pass-1"})
    assert res.status_code == 200 and res.json()["active_workspace_id"] is not None
