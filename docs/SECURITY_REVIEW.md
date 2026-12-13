# Security review

## Current state (AgentAxis R1, 2026-12-13)

This section replaces the parts of the historical review below that no longer apply.

| Area | Now |
|---|---|
| Sign-in | Real accounts: email + password (scrypt hashes), opaque session tokens stored as hashes, HTTP-only `axs_session` cookie (`Secure` with `COOKIE_SECURE=true`). Log-in and joining are rate-limited. The demo user switcher is gone |
| Cross-site requests | A request guard refuses data-changing requests that carry the login cookie but come from another website (tested) |
| Workspaces | The server takes the workspace from the session; the browser never sends one. Invite keys are stored as hashes and work a limited number of times |
| Permissions | Discord-style roles; every action checks a permission (for example `projects.manage`, `tasks.review`, `audit.view`). The owner has all permissions |
| Isolation sweep | `test_security.py` calls all 18 API routes that take an id as another workspace: every one answers 404 and nothing changes. All 48 routes are covered; a new route fails the tests until it is added |
| Removed in R1 | AI agents, their tools and sensitive-tool approvals, and automatic evaluations of people no longer exist, so their risks are gone too. Paid AI provider settings were removed; only the built-in rules run |
| Privacy | Review ratings and comments are visible only to reviewers and the person concerned; lessons never contain names, ratings or review comments |
| Known limits | No Content-Security-Policy yet; API docs at `/docs` while the server runs; lesson redaction is pattern-based; SQLite suits one machine |

Backend tests: 162, all passing (`backend/tests`).

---

## Historical review (WorkforceOS, Day 3, M10)

Scope: the WorkforceOS MVP as of milestone M10. This review covers what the demo needs to be safe and honest. It is
**not** a production security assessment.

## Summary

| Area | Result |
|---|---|
| Dependency vulnerabilities | **None found**: `npm audit` (432 frontend packages), `pip-audit` (34 backend packages) |
| Organization isolation | **Holds on every route**: tested automatically on all 32 API routes |
| Permissions | **Holds**: every data-changing route refuses anonymous, unknown and (where managers-only) employee callers |
| Privacy | Evaluations, review details, archive reasons and the audit log are private to managers (and the person concerned, for their own evaluations and reviews) |
| Error handling | Unexpected errors return a generic message; internals go to the server log only |
| Database safety | No hand-written SQL in application code; every change is one transaction; the original database is never touched by tests or tools |
| Fixed in this review | 5 low-severity items (below) |
| Known limits | Demo login is not real authentication (see "Known limits") |

## How it was checked

### Automated tests (`backend/tests/test_security.py`, 21 tests)
The route list comes from the API's own OpenAPI description. **A new route makes the tests fail until it is added to
the sweep**, so future endpoints can't silently skip these checks.

* **Isolation sweep:** all 18 routes that take an id are called by another organization (Orbit) with real Nova ids.
  Every one answers **404**, and a snapshot of every table, task status, project stage and approval shows **nothing
  changed**.
* **Leak check:** every list endpoint called by Orbit is searched for Nova's names, people and project titles: none.
* **Client can't choose the organization:** `X-Org-Id` headers are ignored; an `org_id` field is rejected (422).
* **Authentication:** every protected route answers **401** for no user, an unknown user and an injection-style user name.
* **Employees:** every data-changing route that is managers-only answers **403** for an employee, and nothing changes.
  (Employees may start and submit only their **own** tasks.) Employees can still read what they should (200).
* **Public routes** (`/api/health`, `/api/ai/status`) contain no keys, secrets or tokens.
* **Errors:** a forced crash returns `500` with a generic message, no file paths, stack trace or exception name.
  Unknown routes 404, wrong methods 405, malformed JSON / oversized / wrongly typed input 422, with nothing saved.
* **Input limits:** search and filter parameters have maximum lengths and allowed values (422 otherwise).
* **Injection-style input** (`' OR 1=1 --`, `"; DROP TABLE tasks; --`, `<script>…`) in searches is treated as plain
  text; all data is still there.
* **Headers and CORS:** security headers on every response; CORS allows only the frontend origin, only GET/POST,
  only the two headers used, and no cookies.

### Earlier milestone tests that also cover security
Tenant isolation, roles and privacy are tested per feature in `test_read_api.py`, `test_planner.py`,
`test_allocation.py`, `test_approval.py`, `test_agent_execution.py`, `test_task_workflow.py`, `test_evaluations.py`,
`test_memory.py` and `test_audit.py` (206 backend tests in total).

### Dependency scans (authorized by the owner)
* `npm audit` sent the package names and versions from `frontend/package-lock.json` to the npm registry: **0
  vulnerabilities** in 432 packages.
* `pip-audit` was run with `uvx` on a list of the backend's 34 pinned package names and versions exported from
  `uv.lock` (no source code, no credentials): **no known vulnerabilities**.

### Manual code review
* No `dangerouslySetInnerHTML`, `eval` or HTML rendering of user or AI text: documents and lessons are shown as plain
  text.
* No hand-written SQL in application code; all queries go through SQLAlchemy with bound parameters.
* API keys are `SecretStr` (hidden in logs and errors); no secrets in the repository (`.env` and `*.db` are
  git-ignored; a secret scan runs before every commit).

## Fixed in this review

| # | Finding | Severity | Fix |
|---|---|---|---|
| 1 | Some search/filter parameters had no length or value limits | Low | Max lengths and allowed values on `/api/memory`, `/api/evaluations`, `/api/audit` |
| 2 | CORS allowed every method and header | Low | Only `GET`/`POST` and `Content-Type`, `X-Demo-User`; no credentials |
| 3 | No security headers | Low | API: `nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: no-referrer`, `Cache-Control: no-store`. Frontend: `nosniff`, `DENY`, `strict-origin-when-cross-origin`, `Permissions-Policy` |
| 4 | Unexpected errors returned an unlogged plain-text 500 | Low | JSON handler with a generic message; full details logged on the server |
| 5 | Links from the API were followed without checking | Info | The frontend only follows internal links (`/…`, never `//…` or `javascript:`) |

Also from M9: employees' dashboard feed no longer shows evaluation, review or lesson-archive activity.

## Known limits (accepted for the demo)

1. **Demo login is not authentication.** Whoever can reach the API can send `X-Demo-User: manager`. The backend
   decides the organization from that user, so a client can't pick an organization, but anyone can pick a user.
   Production needs real sign-in (for example OIDC) and sessions or tokens.
2. **No Content-Security-Policy** yet. Next.js needs inline scripts; a strict policy needs nonces and testing.
3. **No rate limiting** and no request-size limit beyond the field limits.
4. **API docs are public** at `/docs` while the server runs (fine locally; turn off in production).
5. **Redaction is pattern-based.** It removes keys, passwords, emails and phone numbers from lessons, but can't
   recognize every personal detail in free text. The UI warns managers, and lessons can be archived.
6. **SQLite** suits a single-machine demo. Production would use PostgreSQL (the models are portable; see
   `docs/MIGRATIONS.md`).
7. **Original database not migrated:** `backend/workforceos.db` is at revision `f0a4e7665e0b`; the app needs
   `9bad84e2455e`. The app doesn't check this at startup: on the old revision `/api/health` still reports ok and most
   pages load, but creating a project and the Memory page fail with a generic error (found in the 2026-11-18
   release review). On the owner's machine, always start the backend with `--env-file browser-test.env`. The
   original is only migrated with the owner's approval (`docs/MIGRATIONS.md`).
   _Resolved on 2026-12-13: AgentAxis uses its own `agentaxis.db`, and the old databases were deleted on 2026-12-13 with the owner's approval._

## Database safety

* Tests use temporary databases only; a guard in `tests/conftest.py` points `DATABASE_URL` at a throwaway file before
  any app code loads, and blocks all non-local network connections.
* Browser testing uses a throwaway database on spare ports, never `agentaxis.db` (see "How to run" in `PROGRESS.md`).
  _(At the time of this review it used `workforceos.browser-test.db`; the old databases were deleted on 2026-12-13 with the owner's approval.)_
* The seed tool's reset only touches the two demo organizations (by slug), needs `--yes`, and refuses non-SQLite
  databases.
* Every feature writes in one transaction; failures roll back completely (tested per feature).
* The original database's hash and timestamp were verified unchanged after every milestone.
