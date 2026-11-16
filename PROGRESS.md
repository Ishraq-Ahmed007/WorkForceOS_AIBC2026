# WorkforceOS: Progress Log

_Last updated: 2026-11-16 (Day 1)_

## Current status
**Day 1, step 5 of 8 (read APIs) is next.** The backend foundation, database schema, demo seed data and a safe reset tool are done and tested. The read APIs and frontend have not been started.

| Area | Status |
|---|---|
| Backend foundation (FastAPI, settings, DB, tenant context, audit) | ✅ Done |
| Database schema (17 tables, Alembic migrations) | ✅ Done |
| Industry package (`software_company.yaml`) + seed | ✅ Done |
| Safe demo reset (dry run, `--yes`, demo orgs only, SQLite only) | ✅ Done |
| Read APIs (dashboard, orgs, employees, agents) | ⏳ Next |
| Frontend | ⏳ Not started |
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
- **Tests**: 12 passing (`backend/tests/test_seed_reset.py`). They cover path resolution, migrations matching the models, the slug backfill, seed idempotency, reset dry run, demo-only reset with a third org preserved, and refusing non-SQLite databases. All tests use temporary databases.

## Known issues / bugs
- `starlette.testclient` prints a deprecation warning that recommends `httpx2`. It's harmless for now; revisit when API tests are added.
- `uv python install 3.12` reported an error creating its "minor version" shortcut on this machine. The Python 3.12.16 interpreter itself works, and `uv sync` uses it.
- Git warns about LF→CRLF line endings on Windows. This is harmless and may be normalised later with `.gitattributes`.

## Next steps
1. Read APIs: dashboard, organization and departments, employees and employee profiles, AI agents.
2. API tests: demo manager access, employee access, organization isolation, response shapes.
3. Frontend scaffold (Next.js + Tailwind + shadcn/ui), demo user switcher, dashboard, employees and agents pages.
4. Day 2: LLM provider abstraction + DemoProvider, then the project pipeline.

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
- feat: add demo seed data and safe demo-only reset (+ PROGRESS.md)
