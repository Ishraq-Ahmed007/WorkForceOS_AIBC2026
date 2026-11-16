# WorkforceOS: Progress Log

_Last updated: 2026-11-17 (end of Day 1)_

## Current status
**Day 1 is complete. Day 2 (the AI core) is next.** The backend (foundation, schema, seed, safe reset, read APIs) and the first frontend pages (dashboard, employees, employee profile, AI agents) work end to end against the real API. 26 backend tests pass. The frontend lint, TypeScript check and production build all pass.

| Area | Status |
|---|---|
| Backend foundation (FastAPI, settings, DB, tenant context, audit) | ✅ Done |
| Database schema (17 tables, Alembic migrations) | ✅ Done |
| Industry package (`software_company.yaml`) + seed | ✅ Done |
| Safe demo reset (dry run, `--yes`, demo orgs only, SQLite only) | ✅ Done |
| Read APIs (dashboard, orgs, employees, agents) | ✅ Done |
| Frontend: shell, user switcher, dashboard, employees, profile, agents | ✅ Done |
| AI pipeline (plan → allocate → approve → execute → evaluate → remember) | ⏳ Day 2 (next) |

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
- **Frontend** (Next.js 16.4.6, React 19, Tailwind 4, in `frontend/`):
  - **App shell**: sidebar navigation (turns into a top bar on phones), organization name, "Demo AI mode" badge, a Manager/Employee switcher remembered in the browser, and a "demo security only" footer. Day 2 and 3 sections are shown greyed out.
  - **Dashboard**: 6 KPI tiles, workload by department, pending approvals (managers only) and recent activity.
  - **Employees**: table with search (name, title or skill), department filter, availability badge, workload bar and top skills.
  - **Employee profile**: capacity, open work, workload, skill levels, assigned tasks, and evaluations with the privacy rule and a responsible-AI note.
  - **AI Agents**: capabilities, allowed tools (sensitive tools marked "needs approval") and run statistics.
  - Loading, error ("backend not reachable" with the start command), empty and 404 states.
  - Uses the system font, so no Google font download and the demo also works offline.
  - The frontend only sends `X-Demo-User`, never an organization ID.
- **Tests**: 26 backend tests passing, all on temporary databases.
  - `test_seed_reset.py` (12): path resolution, migrations matching the models, the slug backfill, seed idempotency, reset dry run, demo-only reset with a third org preserved, refusing non-SQLite databases.
  - `test_read_api.py` (14): rejection of a missing or unknown user, manager access, employee access, evaluation visibility, org-scoped lists, cross-org 404s, ignored client org IDs, dashboard and profile figures.
  - The frontend was checked manually in the browser: every page, the department filter, the role switch and evaluation privacy.

## Decisions changed from the plan
- **shadcn/ui was replaced by small hand-written Tailwind components** (`frontend/src/components/ui.tsx`). Four pages didn't justify about five extra libraries and an interactive setup step. These components can be swapped for shadcn later if needed.

## Known issues / bugs
- Fixed today:
  - The production build failed because the sidebar and profile page read the URL outside a `<Suspense>` boundary (required by Next.js 16 for dynamic routes like `/employees/[id]`).
  - Invalid HTML: a `<div>` inside a `<p>` in `StatTile`.
- The browser console in the preview pane shows a `getComputedStyle` error from an injected anonymous script. It doesn't come from our code.
- `starlette.testclient` prints a deprecation warning that recommends `httpx2`. It's harmless; the tests suppress it at import.
- Workload counts only tasks assigned to humans that aren't done yet. Agents' open tasks are counted separately in the agent stats.
- `uv python install 3.12` reported an error creating its "minor version" shortcut on this machine. The Python 3.12.16 interpreter itself works, and `uv sync` uses it.
- Git warns about LF→CRLF line endings on Windows. This is harmless and may be normalised later with `.gitattributes`.
- There are no automated frontend tests yet. The frontend is covered by lint, type-check, build and manual browser checks.

## Next steps (Day 2)
1. LLM provider interface + DemoProvider (Anthropic/OpenAI-compatible used only if a key is set).
2. `ProjectPipeline` with `plan` stage + "New Project" natural-language page + project page.
3. Allocation service (deterministic scoring + explanations) + unit tests.
4. Approval API and UI (approve / override / approve all).
5. Agent tool registry + agent runner + artifact saving + sensitive-tool approval.
6. Task board with status transitions.

## How to run (current)
Backend (terminal 1):
```bash
cd backend
uv sync
.venv/Scripts/python -m alembic upgrade head
.venv/Scripts/python -m app.seed
.venv/Scripts/python -m uvicorn app.main:app --reload --port 8000
```
Frontend (terminal 2):
```bash
cd frontend
npm ci
npm run dev
```
Open http://localhost:3000. Tests: `cd backend` then `.venv/Scripts/python -m pytest`.

## Commit history (milestones)
- `9a31652` chore: establish WorkforceOS backend foundation
- `1d92746` feat: add demo seed data and safe demo-only reset
- `87cefcf` feat: add read APIs for dashboard, organization, employees and agents
- feat: add frontend shell, dashboard, employees and agents pages
