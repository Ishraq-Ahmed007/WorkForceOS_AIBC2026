# WorkforceOS: Progress Log

_Last updated: 2026-11-16 (Day 1)_

## Current status
**Day 1, the backend part is complete. The frontend is next.** The foundation, schema, seed data, safe reset and read APIs are done and tested (26 tests passing). The frontend has not been started.

| Area | Status |
|---|---|
| Backend foundation (FastAPI, settings, DB, tenant context, audit) | ✅ Done |
| Database schema (17 tables, Alembic migrations) | ✅ Done |
| Industry package (`software_company.yaml`) + seed | ✅ Done |
| Safe demo reset (dry run, `--yes`, demo orgs only, SQLite only) | ✅ Done |
| Read APIs (dashboard, orgs, employees, agents) | ✅ Done |
| Frontend | ⏳ Next |
| AI pipeline (plan → allocate → approve → execute → evaluate → remember) | ⏳ Day 2 |

## Completed features
- **Backend foundation**: FastAPI app, `/api/health`, `/api/me`. The organization is resolved on the backend from the `X-Demo-User` header (demo security only). Includes scoping helpers (`scoped_select`, `get_scoped_or_404`), `require_manager` and an audit-log service.
- **Database**: SQLAlchemy 2.0 models with portable types. Every tenant table has an indexed `org_id`. Two Alembic migrations: the initial schema and the organization `slug`.
- **Database path**: relative SQLite paths resolve to `backend/`, so the API, Alembic and the seed script always share `backend/workforceos.db`.
- **Industry package**: 18 skills, 4 departments, 10 task templates and the demo org definition, validated on load (typos fail with a clear message).
- **Seed data**:
  - Nova Software Inc. (`nova-software`): 4 departments, 15 employees with skills and availability, 4 AI agents, manager and employee demo users, one ongoing project with 8 tasks (gives realistic workloads).
  - Orbit Fintech Ltd. (`orbit-fintech`): a small second org used for tenant-isolation tests.
- **Seed/reset CLI** (`python -m app.seed`):
  - Plain runs never duplicate data.
  - `--reset` alone is a dry run.
  - `--reset --yes` deletes and re-seeds only the demo orgs.
  - It refuses non-SQLite databases, never drops tables and never touches migration history.
- **Read APIs** (all require `X-Demo-User`; every query is limited to the caller's organization):
  - `GET /api/dashboard`: KPIs, workload per department, the 10 latest audit events and pending approvals (the approval list is shown to managers only).
  - `GET /api/organization`, `GET /api/departments`: organization info, departments with headcount.
  - `GET /api/employees?department_id=`: skills, availability label, open hours and workload ratio.
  - `GET /api/employees/{id}`: profile with assigned tasks. Evaluations are visible only to managers and to the employee themself.
  - `GET /api/agents`, `GET /api/agents/{id}`: capabilities, allowed tools, run statistics and recent runs.
  - Records from another organization return 404. A client-supplied `X-Org-Id` or `org_id` is ignored.
- **Tests**: 26 passing, all on temporary databases.
  - `test_seed_reset.py` (12): path resolution, migrations matching the models, the slug backfill, seed idempotency, reset dry run, demo-only reset with a third org preserved, refusing non-SQLite databases.
  - `test_read_api.py` (14): rejection of a missing or unknown user, manager access, employee access, evaluation visibility, org-scoped lists, cross-org 404s, ignored client org IDs, dashboard and profile figures.

## Known issues / bugs
- `starlette.testclient` prints a deprecation warning that recommends `httpx2`. It's harmless; the tests suppress it at import.
- Workload counts only tasks assigned to humans that aren't done yet. Agents' open tasks are counted separately in the agent stats.
- `uv python install 3.12` reported an error creating its "minor version" shortcut on this machine. The Python 3.12.16 interpreter itself works, and `uv sync` uses it.
- Git warns about LF→CRLF line endings on Windows. This is harmless and may be normalised later with `.gitattributes`.

## Next steps
1. Frontend scaffold (Next.js + Tailwind + shadcn/ui), API client, demo user switcher, demo-mode badge.
2. Pages: dashboard, employees list and profile, agents list.
3. Day 2: LLM provider abstraction + DemoProvider, then the project pipeline.

## How to run (current)
```bash
cd backend
uv sync
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m app.seed
.venv/Scripts/python -m pytest
.venv/Scripts/python -m uvicorn app.main:app --reload
```

## Commit history (milestones)
- `9a31652` chore: establish WorkforceOS backend foundation
- `1d92746` feat: add demo seed data and safe demo-only reset
- feat: add read APIs for dashboard, organization, employees and agents
