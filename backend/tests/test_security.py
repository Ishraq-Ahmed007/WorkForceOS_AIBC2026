"""Security sweep (temporary databases, no network).

* Organization isolation: EVERY API route that takes an id is called by
  another organization with real ids; all must answer 404 and change nothing.
  Every list endpoint must leak none of the other organization's data.
* Permissions: every route except sign-up/log-in refuses anonymous callers and
  invalid session tokens (401); every permission-protected action refuses a
  member without that permission (403).
* Error handling: unexpected errors give a generic message, never internals.
* Hardening: security headers, CORS limited to the frontend, input limits.

The route list comes from the API's own OpenAPI description, so a NEW route
fails these tests until it is added to the tables below.
"""
import warnings
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select, text

from app.main import app
from app.modules.assistant import service as assistant_service
from app.modules.employees.models import Employee
from tests.conftest import EMPLOYEE, MANAGER, NOBODY, ORBIT, SAMPLE_DESCRIPTION, ctx_of
from tests.test_task_workflow import BACKEND, REQUIREMENTS, lookup, staffed_project, to_review

with warnings.catch_warnings():
    warnings.simplefilter("ignore")
    from fastapi.testclient import TestClient

PUBLIC_ROUTES = {("GET", "/api/health"), ("GET", "/api/ai/status"),
                 ("POST", "/api/auth/register"), ("POST", "/api/auth/login")}
# Need a login, but act on the caller's own account (not on workspace data), so the
# "employee is refused" sweep doesn't apply; they have their own tests (test_workspaces.py).
ACCOUNT_ROUTES = {("POST", "/api/auth/logout"), ("POST", "/api/auth/password"), ("GET", "/api/auth/me"),
                  ("POST", "/api/workspaces"), ("POST", "/api/workspaces/join"),
                  ("POST", "/api/workspaces/{org_id}/switch"), ("POST", "/api/workspace/leave")}

# Valid bodies, so a refusal can only come from the access rules (never from validation).
BODIES = {
    "/api/projects": {"title": "Sweep project", "description": SAMPLE_DESCRIPTION},
    "/api/projects/{project_id}/tasks": {"title": "Sweep task"},
    "/api/projects/{project_id}/allocate": {},
    "/api/tasks/{task_id}/assign": {"employee_id": 1},
    "/api/tasks/{task_id}/start": {},
    "/api/tasks/{task_id}/submit": {},
    "/api/tasks/{task_id}/review": {"rating": 4, "outcome": "accepted"},
    "/api/tasks/{task_id}/lesson": {},
    "/api/memory/{memory_id}/archive": {"reason": "Security sweep"},
    "/api/memory/{memory_id}/restore": {"reason": "Security sweep"},
    "/api/agent/cards/{card_id}/confirm": {},
    "/api/agent/cards/{card_id}/reject": {"reason": "Security sweep"},
    "/api/agent/cards/{card_id}/apply": {},
    "/api/promisedesk/clients": {"name": "Sweep Client", "contact_email": "sweep@example.com"},
    "/api/promisedesk/requests": {"client_id": 1, "body": "Please deliver a product demo by Thursday."},
    "/api/promisedesk/commitments/{commitment_id}/confirm": {"agreed_date": "2026-12-18"},
    "/api/promisedesk/commitments/{commitment_id}/decline": {"reason": "Security sweep"},
    "/api/promisedesk/requests/{request_id}/changes": {"body": "Move the demo to Sunday"},
    "/api/promisedesk/changes/{change_id}/apply": {"items": [{"commitment_id": 1, "new_date": "2030-01-01"}]},
    "/api/promisedesk/changes/{change_id}/reject": {},
    "/api/promisedesk/imap/sync": {},
    "/api/auth/register": {"email": "sweep@example.com", "password": "sweep-password-1", "name": "Sweep"},
    "/api/auth/login": {"email": "sweep@example.com", "password": "sweep-password-1"},
    "/api/auth/logout": {},
    "/api/auth/password": {"current_password": "wrong-password", "new_password": "another-password-2"},
    "/api/workspaces": {"name": "Sweep Workspace"},
    "/api/workspaces/{org_id}/switch": {},
    "/api/workspaces/join": {"code": "AXS-2222-2222-2222-2222"},
    "/api/workspace/leave": {},
    "/api/roles": {"name": "Sweep role", "permissions": []},
    "/api/members/{member_id}/roles": {"role_ids": []},
    "/api/members/{member_id}/remove": {},
    "/api/invites": {"note": "Security sweep"},
    "/api/invites/{invite_id}/revoke": {},
    "/api/plan/redeem": {"code": "LIC-2222-2222-2222-2222"},
}
PATCH_BODIES = {
    "/api/employees/{employee_id}": {"title": "Changed by sweep", "weekly_capacity_hours": 10, "availability": 0.5, "skills": []},
    "/api/workspace": {"name": "Renamed by sweep"},
    "/api/roles/{role_id}": {"name": "Renamed by sweep"},
}
DELETE_ROUTES = {"/api/roles/{role_id}"}
# Data-changing routes an employee may call (only for their OWN tasks).
EMPLOYEE_ALLOWED = {"/api/tasks/{task_id}/start", "/api/tasks/{task_id}/submit"}
MANAGER_ONLY_GETS = {"/api/audit", "/api/invites", "/api/agent/cards", "/api/agent/runs",
                     "/api/promisedesk/clients", "/api/promisedesk/requests", "/api/promisedesk/commitments",
                     "/api/memory/decisions", "/api/promisedesk/commitments/{commitment_id}/check"}


def routes() -> list[tuple[str, str]]:
    spec = TestClient(app).get("/openapi.json").json()
    return sorted((m.upper(), p) for p, ops in spec["paths"].items() for m in ops)


@pytest.fixture
def world(client, session_factory):
    """Nova data of every kind: projects, tasks, suggestions, reviews, a lesson, an invite, roles."""
    p = staffed_project(client, session_factory, {BACKEND: "Aisha Okonkwo"})
    to_review(client, p.tasks[REQUIREMENTS])
    client.post(f"/api/tasks/{p.tasks[REQUIREMENTS]}/review", headers=MANAGER, json={"rating": 4, "outcome": "accepted"})
    memory_id = client.get("/api/memory", headers=MANAGER).json()["results"][0]["id"]
    invite_id = client.post("/api/invites", headers=MANAGER, json={"note": "for the sweep"}).json()["id"]
    me = client.get("/api/me", headers=MANAGER).json()
    aisha = next(m for m in client.get("/api/members", headers=MANAGER).json() if m["name"] == "Aisha Okonkwo")
    manager_role = next(r for r in client.get("/api/roles", headers=MANAGER).json() if r["name"] == "Manager")
    ids = {
        "project_id": p.id, "task_id": p.tasks[REQUIREMENTS],
        "employee_id": lookup(session_factory, Employee, "Priya Sharma"),
        "memory_id": memory_id,
        "invite_id": invite_id, "member_id": aisha["id"], "role_id": manager_role["id"],
        "org_id": me["organization"]["id"],
    }
    promise_client = client.post("/api/promisedesk/clients", headers=MANAGER,
                                 json={"name": "Sweep Client", "contact_email": "sweep@example.com"}).json()
    ids["promisedesk_client_id"] = promise_client["id"]
    promise_request = client.post("/api/promisedesk/requests", headers=MANAGER,
                                  json={"client_id": promise_client["id"],
                                        "body": "Please deliver a product demo by Thursday."}).json()
    ids["commitment_id"] = promise_request["commitments"][0]["id"]
    ids["request_id"] = promise_request["id"]
    client.post(f"/api/promisedesk/commitments/{ids['commitment_id']}/confirm", headers=MANAGER, json={"agreed_date": "2030-01-01"})
    ids["change_id"] = client.post(f"/api/promisedesk/requests/{ids['request_id']}/changes", headers=MANAGER,
                                   json={"body": "Move the demo to 5 January 2030"}).json()["id"]
    with session_factory() as db:
        ctx = ctx_of(db, "manager")
        run = assistant_service.start_run(db, ctx, "worker", "security sweep")
        card = assistant_service.propose_card(
            db, ctx, run_id=run.id, kind="task.assign",
            payload={"task_id": p.tasks[REQUIREMENTS], "employee_id": ids["employee_id"], "reason": "Sweep"},
            summary="Security sweep card", citations=[], proposed_by="axis", idempotency_key="sweep-agent-card")
        db.commit()
        ids["card_id"] = card.id
    return SimpleNamespace(project=p, ids=ids)


def url(path: str, ids: dict) -> str:
    return path.format(**ids)


def call(client, method, path, ids, headers):
    if method == "GET":
        return client.get(url(path, ids), headers=headers)
    if method == "PATCH":
        return client.patch(url(path, ids), headers=headers, json=PATCH_BODIES[path])
    if method == "DELETE":
        return client.delete(url(path, ids), headers=headers)
    return client.post(url(path, ids), headers=headers, json=BODIES[path])


def snapshot(session_factory) -> dict:
    """Row count of every table, plus every task's status and assignee and every project's status."""
    with session_factory() as db:
        tables = [r[0] for r in db.execute(text("SELECT name FROM sqlite_master WHERE type='table'"))]
        counts = {t: db.execute(text(f'SELECT COUNT(*) FROM "{t}"')).scalar_one() for t in tables}
        counts["task_states"] = db.execute(text(
            "SELECT GROUP_CONCAT(id || ':' || status || ':' || COALESCE(assignee_id, '-')) FROM tasks")).scalar_one()
        counts["projects"] = db.execute(text("SELECT GROUP_CONCAT(id || ':' || status) FROM projects")).scalar_one()
        counts["proposals"] = db.execute(text("SELECT GROUP_CONCAT(id || ':' || status) FROM assignment_proposals")).scalar_one()
        return counts


# ------------------------------------------------------------ coverage guard
def test_every_route_is_covered_by_this_sweep():
    all_routes = routes()
    assert len(all_routes) == 67, "A route was added or removed: update the security sweep tables."
    for method, path in all_routes:
        if method == "POST":
            assert path in BODIES, f"Add a body for {path} to BODIES"
        elif method == "PATCH":
            assert path in PATCH_BODIES, f"Add a body for {path} to PATCH_BODIES"
        elif method == "DELETE":
            assert path in DELETE_ROUTES, f"Add {path} to DELETE_ROUTES"
        else:
            assert method == "GET", f"Unexpected method {method} {path}: add it to the sweep"


# ---------------------------------------------------------------- isolation
def test_another_organization_gets_404_on_every_route_with_an_id(client, session_factory, world):
    before = snapshot(session_factory)
    checked = []
    for method, path in routes():
        if "{" not in path:
            continue
        res = call(client, method, path, world.ids, ORBIT)
        assert res.status_code == 404, f"{method} {path} -> {res.status_code}: {res.text[:200]}"
        checked.append(path)
    assert len(checked) == 28  # 4 reads + 22 actions + 2 commitment decisions that take an id
    assert snapshot(session_factory) == before  # nothing was read into or changed by the other org


def test_list_endpoints_leak_nothing_to_another_organization(client, world):
    nova_markers = ["Nova", "Priya", "Elena", "Aisha", "Customer Feedback", "Mobile App", SAMPLE_DESCRIPTION[:20]]
    for method, path in routes():
        if method != "GET" or "{" in path or (method, path) in PUBLIC_ROUTES:
            continue
        res = client.get(path, headers=ORBIT)
        assert res.status_code == 200, f"{path} -> {res.status_code}"
        for marker in nova_markers:
            assert marker not in res.text, f"{path} leaked '{marker}' to another organization"


def test_ids_are_never_trusted_from_the_client(client, world):
    headers = {**MANAGER, "X-Org-Id": "2", "X-Organization": "2"}
    assert client.get("/api/me", headers=headers).json()["organization"]["name"] == "Nova Software Inc."
    res = client.post("/api/projects", headers=MANAGER, json={"title": "Sneaky", "org_id": 2})
    assert res.status_code == 422  # unknown fields are rejected, so an org can't be chosen


# -------------------------------------------------------------- permissions
def test_every_protected_route_rejects_anonymous_and_unknown_users(client, world):
    for method, path in routes():
        if (method, path) in PUBLIC_ROUTES:
            continue
        for headers in ({}, NOBODY, {"Authorization": "Bearer test-token-elena'--"}, {"Authorization": "test-token-elena"}):
            res = call(client, method, path, world.ids, headers)
            assert res.status_code == 401, f"{method} {path} with {headers} -> {res.status_code}"


def test_employees_are_refused_manager_only_actions(client, session_factory, world):
    before = snapshot(session_factory)
    for method, path in routes():
        if (method, path) in PUBLIC_ROUTES:
            continue
        if (method, path) in ACCOUNT_ROUTES:
            continue
        if method != "GET" or path in MANAGER_ONLY_GETS:
            res = call(client, method, path, world.ids, EMPLOYEE)
            # start/submit are allowed for the employee's OWN tasks; this task belongs to Mei.
            assert res.status_code == 403, f"{method} {path} as employee -> {res.status_code}: {res.text[:200]}"
    assert snapshot(session_factory) == before


def test_employees_can_read_what_they_should(client, world):
    for method, path in routes():
        if method != "GET" or (method, path) in PUBLIC_ROUTES or path in MANAGER_ONLY_GETS:
            continue
        res = client.get(url(path, world.ids), headers=EMPLOYEE)
        assert res.status_code == 200, f"{path} as employee -> {res.status_code}"


def test_public_routes_reveal_no_secrets(client):
    for _, path in PUBLIC_ROUTES:
        body = client.get(path).text.lower()
        assert all(word not in body for word in ("key", "secret", "password", "token", "sk-"))


# ----------------------------------------------------------- error handling
def test_unexpected_errors_never_show_internals(client, monkeypatch):
    import app.modules.dashboard.router as dashboard

    def explode(*args, **kwargs):
        raise RuntimeError("internal detail: C:/secret/path.py line 42")

    monkeypatch.setattr(dashboard, "list_employees", explode)
    safe_client = TestClient(app, raise_server_exceptions=False)
    res = safe_client.get("/api/dashboard", headers=MANAGER)
    assert res.status_code == 500
    assert res.json() == {"detail": "Something went wrong on the server. Nothing was saved; please try again."}
    assert "secret" not in res.text and "Traceback" not in res.text and "RuntimeError" not in res.text
    assert res.headers["X-Content-Type-Options"] == "nosniff"


def test_clear_errors_for_bad_requests(client, session_factory, world):
    assert client.get("/api/does-not-exist", headers=MANAGER).status_code == 404
    assert client.delete("/api/projects", headers=MANAGER).status_code == 405
    before = snapshot(session_factory)
    bad_json = client.post("/api/projects", headers={**MANAGER, "Content-Type": "application/json"}, content=b"{not json")
    assert bad_json.status_code == 422
    assert client.post("/api/projects", headers=MANAGER, json={"title": "x" * 201}).status_code == 422
    assert client.post("/api/projects", headers=MANAGER, json={"title": "Ok", "description": "x" * 5001}).status_code == 422
    assert client.post("/api/projects", headers=MANAGER, json=["not", "an", "object"]).status_code == 422
    assert snapshot(session_factory) == before


@pytest.mark.parametrize("path, params", [
    ("/api/memory", {"q": "x" * 301}),
    ("/api/memory", {"skill": "x" * 101}),
    ("/api/memory", {"kind": "secrets"}),
    ("/api/audit", {"entity_type": "user"}),
    ("/api/audit", {"q": "x" * 201}),
    ("/api/employees", {"department_id": "1 OR 1=1"}),
    ("/api/tasks", {"mine": "maybe"}),
])
def test_input_limits(client, path, params):
    assert client.get(path, headers=MANAGER, params=params).status_code == 422


def test_search_input_is_treated_as_text(client, session_factory, world):
    for q in ("' OR 1=1 --", "%", "_", "\"; DROP TABLE tasks; --", "<script>alert(1)</script>"):
        assert client.get("/api/memory", headers=MANAGER, params={"q": q}).status_code == 200
        assert client.get("/api/audit", headers=MANAGER, params={"q": q}).status_code == 200
    with session_factory() as db:
        assert db.scalar(select(func.count()).select_from(text("tasks"))) > 0  # still there


# ---------------------------------------------------------------- hardening
def test_security_headers_on_every_response(client):
    for res in (client.get("/api/health"), client.get("/api/me", headers=MANAGER), client.get("/api/me")):
        assert res.headers["X-Content-Type-Options"] == "nosniff"
        assert res.headers["X-Frame-Options"] == "DENY"
        assert res.headers["Cache-Control"] == "no-store"


def test_cors_only_allows_the_frontend(client):
    preflight = {"Access-Control-Request-Method": "POST", "Access-Control-Request-Headers": "content-type,authorization"}
    ok = client.options("/api/projects", headers={"Origin": "http://localhost:3000", **preflight})
    assert ok.status_code == 200 and ok.headers["access-control-allow-origin"] == "http://localhost:3000"
    assert ok.headers["access-control-allow-credentials"] == "true"
    evil = client.options("/api/projects", headers={"Origin": "https://evil.example", **preflight})
    assert "access-control-allow-origin" not in evil.headers
    put = client.options("/api/projects", headers={"Origin": "http://localhost:3000",
                                                    "Access-Control-Request-Method": "PUT"})
    assert put.status_code == 400
    simple = client.get("/api/health", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in simple.headers


def test_cookie_requests_from_other_websites_are_refused(client, session_factory):
    """Cross-site request forgery: another site can't use a member's login cookie to change things."""
    client.cookies.set("axs_session", "test-token-elena")
    before = snapshot(session_factory)
    evil = client.post("/api/projects", headers={"Origin": "https://evil.example"}, json={"title": "Forged"})
    assert evil.status_code == 403
    assert snapshot(session_factory) == before
    assert client.get("/api/me", headers={"Origin": "https://evil.example"}).status_code == 200  # reading is harmless
    ok = client.post("/api/projects", headers={"Origin": "http://localhost:3000"}, json={"title": "Real project"})
    assert ok.status_code == 201
    client.cookies.clear()
