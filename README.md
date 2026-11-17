# WorkforceOS

**An AI operating system for organizations where people and AI agents work together.**

A manager describes a project in plain English. WorkforceOS:

1. splits it into tasks,
2. recommends who should do each task (a person or an AI agent) and explains why,
3. waits for the manager's approval,
4. lets AI agents do their tasks through safe, permission-checked tools,
5. moves every task through review,
6. writes an evidence-based evaluation of each finished task for the manager to check,
7. saves what the team learned as searchable organizational memory, and
8. records everything in an audit log.

This repository is a competition MVP. It shows one industry package: a fictional **software company, "Nova Software
Inc."** (15 employees, 4 AI agents). A second organization, "Orbit Fintech Ltd.", exists only to prove that
organizations can't see each other's data.

> ⚠️ **Demo only, not production software.**
> * **Login is a demo switcher** (Manager / Employee), not real authentication. See [Security limits](#security-limits).
> * **AI runs in Demo AI mode**: offline, deterministic templates, not a language model. See [Demo AI mode](#demo-ai-mode).

---

## Contents
- [Features](#features)
- [How it is built](#how-it-is-built)
- [Setup on Windows (from a fresh clone)](#setup-on-windows-from-a-fresh-clone)
- [Using the app](#using-the-app)
- [Demo AI mode](#demo-ai-mode)
- [Running the tests](#running-the-tests)
- [Resetting the demo data](#resetting-the-demo-data)
- [Security limits](#security-limits)
- [Troubleshooting](#troubleshooting)
- [Documentation](#documentation)
- [Responsible AI notes](#responsible-ai-notes)

---

## Features

| Feature | Where | Details |
|---|---|---|
| Plan a project from a plain-English goal | **Projects → New project** | Keyword and template matching (Demo AI) |
| Explainable human/AI recommendations | Project page | Top 3 candidates per task, score breakdown + sentence. [docs/ALLOCATION.md](docs/ALLOCATION.md) |
| Manager approval | Project page | Approve, override (with a reason) or reject. Nothing is assigned before this |
| Safe AI agent execution | Project or task page → *Run AI agent* | Fixed tools only, allow lists, sensitive tools need approval. [docs/AGENT_SAFETY.md](docs/AGENT_SAFETY.md) |
| Task workflow and reviews | **Tasks** | To do → In progress → Review → Done, or back for rework. [docs/TASK_WORKFLOW.md](docs/TASK_WORKFLOW.md) |
| Evidence-based evaluations | **Evaluations** | Per task, cites evidence or says "insufficient evidence"; the manager decides. [docs/EVALUATIONS.md](docs/EVALUATIONS.md) |
| Organizational memory | **Memory** | Lessons from accepted work, searchable, used by AI agents. [docs/MEMORY.md](docs/MEMORY.md) |
| Audit log | **Audit log** (managers only) | Every important action in plain language, with filters |
| Dashboards and directories | **Dashboard, Employees, Agents** | Workload, skills, agent tools and run history |
| Organization isolation | Everywhere | The backend decides the organization; tested on every API route. [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md) |

## How it is built

```
Browser ── Next.js frontend (port 3000) ──HTTP/JSON──► FastAPI backend (port 8000) ──► SQLite file
                                                        ├─ modules/  business rules; the only code that saves data
                                                        └─ ai/       proposes only: project planner and
                                                                     AI agents' documents (permission-checked tools)
```

* **Frontend:** Next.js 16, React 19, TypeScript, Tailwind CSS 4 (in `frontend/`).
* **Backend:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic migrations, Pydantic (in `backend/`).
* **Database:** one SQLite file, `backend/workforceos.db`. The models use portable column types, so PostgreSQL would
  work for the data model (see [docs/MIGRATIONS.md](docs/MIGRATIONS.md)).
* **AI:** a provider interface with a Demo provider (the only active one) and two registered, disabled real providers.
  See [docs/AI_PROVIDERS.md](docs/AI_PROVIDERS.md).
* **One modular monolith:** no Docker, queues, Redis or cloud services. Everything runs on your machine.

---

## Setup on Windows (from a fresh clone)

These steps were tested on Windows 11 in **PowerShell**. They need no API key and no internet access after the
downloads (Git, Node packages, Python packages).

### 1. Install the tools (once)

| Tool | Version | How to install on Windows | Check |
|---|---|---|---|
| Git | any recent | `winget install --id Git.Git -e` | `git --version` |
| Node.js | 20.9 or newer (tested with 26) | `winget install --id OpenJS.NodeJS.LTS -e` | `node --version` |
| uv (Python manager) | any recent | `winget install --id astral-sh.uv -e` | `uv --version` |

You **don't** need to install Python yourself: `uv` reads `backend/.python-version` and downloads Python 3.12 into
its own folder. (A newer system Python, such as 3.15, is fine to keep: the project ignores it.)

After installing, **close and reopen PowerShell** so the new commands are found.

### 2. Get the code

```powershell
git clone https://github.com/Ishraq-Ahmed007/WorkForceOS_AIBC2026.git WorkForce_AIBC2026
cd WorkForce_AIBC2026
```

### 3. Backend: install, create the database, add demo data, start

> 🛑 **Already have a `backend\workforceos.db` you want to keep?** (For example from an earlier version of this
> project.) Then **stop here**: back it up and follow [docs/MIGRATIONS.md](docs/MIGRATIONS.md) instead of running the
> commands below. `alembic upgrade head` changes the structure of an existing database file. On a fresh clone there is
> no database yet, and these commands simply create a new one.

```powershell
cd backend
uv sync                                   # creates backend\.venv with Python 3.12 and all packages
.venv\Scripts\python -m alembic upgrade head   # creates backend\workforceos.db with all tables
.venv\Scripts\python -m app.seed              # adds Nova Software Inc. and Orbit Fintech Ltd.
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Leave this window open. Check that it works by opening <http://localhost:8000/api/health>: it should show
`"status":"ok"` and `"mode":"demo"`.

**Settings are optional.** The defaults work without a settings file. To change them, copy the example file and edit
the copy (it is git-ignored and must never be committed):

```powershell
Copy-Item ..\.env.example .env     # run inside backend\
```

### 4. Frontend: install and start (in a second PowerShell window)

```powershell
cd WorkForce_AIBC2026\frontend
npm ci          # installs the exact package versions from package-lock.json
npm run dev
```

Open <http://localhost:3000>. You should see the Nova Software dashboard with a **Demo AI mode** badge.

> If PowerShell says *"running scripts is disabled on this system"* for `npm`, use `npm.cmd ci` and `npm.cmd run dev`,
> or see [Troubleshooting](#troubleshooting).

### Starting again later

Two windows, two commands (the database and packages are already there):

```powershell
cd WorkForce_AIBC2026\backend;  .venv\Scripts\python -m uvicorn app.main:app --port 8000
```
```powershell
cd WorkForce_AIBC2026\frontend; npm run dev
```

> **Keeping an older `workforceos.db` and testing on a separate database?** (The project owner's setup.) Start the
> backend with that database's settings file instead, for example
> `.venv\Scripts\python -m uvicorn app.main:app --port 8000 --env-file browser-test.env`, and check that its first
> lines say `Loading environment from 'browser-test.env'`. See
> [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md#starting-the-servers).

### Other ports or a production build (optional)

* The frontend expects the API at `http://localhost:8000`. If you run the API elsewhere, create
  `frontend\.env.local` with `NEXT_PUBLIC_API_URL=http://localhost:8001` (your address), and set
  `FRONTEND_ORIGIN` in `backend\.env` to the frontend's address so the browser is allowed to call the API.
* Production build of the frontend: `npm run build`, then `npm run start`.

---

## Using the app

Pick a user with the switcher in the top bar. There are no passwords (see [Security limits](#security-limits)).

| Demo user | Who | Can |
|---|---|---|
| **Manager** | Elena Petrova, Nova Software Inc. | Create projects, approve assignments, run agents, review work and evaluations, see the audit log |
| **Employee** | Aisha Okonkwo, Nova Software Inc. | See the organization, start and submit **their own** tasks, see their own evaluations |

(The API also knows `orbit-manager`, a manager of the second organization, used by the isolation tests.)

**A short tour as the Manager:**
1. **Projects → New project.** Enter a goal such as *"Build a customer feedback portal with a public API, docs and a
   test plan"* and a deadline, then click **Plan project**. (The planner recognizes words such as *api, portal, login,
   dashboard, analytics, deploy*; requirements, test plan and documentation tasks are always added.)
2. On the project page, read each recommendation and why it was made. To try the Employee steps, set one task's
   **Assign to** to *Aisha Okonkwo* and type a reason (an override) if Aisha isn't already recommended. Then click
   **Approve … assignments**.
3. Click **Run all ready AI agent tasks** (or **Run AI agent** on one task): each agent writes a document with its
   tools and sends its task to review.
4. Switch to **Employee** (top bar). On **Tasks**, click **Start work** on Aisha's task, then **Submit for review**.
5. Switch back to **Manager**. On **Tasks**, in the *In review* column, pick a rating, optionally write a lesson
   learned, and click **Accept work** (or **Send back for rework** with a comment).
6. Accepted work creates an **evaluation** (Evaluations page, waiting for your decision) and a **lesson** (Memory page).
7. Search **Memory** (for example *load test*), and see every step in the **Audit log**.

A timed, step-by-step script for presenting this (about 7 minutes, with reset and fallback instructions) is in
[docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md).

## Demo AI mode

WorkforceOS has one AI interface with three providers. **Only the Demo provider is active.**

| Provider | Status | What it does |
|---|---|---|
| `demo` | **Active (the default)** | Offline and deterministic. Plans come from task templates in `backend/app/industry/software_company.yaml`, matched by keywords in the goal. AI agents' documents come from templates filled with the real task, project and lessons |
| `anthropic` | Registered, **disabled** | Refuses to run. No code calls the network |
| `openai_compat` | Registered, **disabled** | Refuses to run. No code calls the network |

What this means for the demo:
* **It is not a language model.** The planner recognizes keywords and fills templates, and the UI says so with a
  **Demo AI mode** badge. The same goal always gives the same plan.
* **It needs no API key, no internet and costs nothing.** It works on a stage without Wi-Fi.
* **The numbers are real.** Allocation scores and their explanations, evaluations and memory search are ordinary, deterministic code (not AI)
  working on the real data, in every mode.
* `GET /api/ai/status` shows which provider is active and why (for example *"LLM_PROVIDER is set to 'demo'"*). It never
  shows keys.

Setting `LLM_PROVIDER=anthropic` plus a key does **not** switch on a real model: the backend still uses Demo AI and
reports *"real LLM integration is not enabled in this phase"*. How real providers would be configured and what
enabling them would take is in [docs/AI_PROVIDERS.md](docs/AI_PROVIDERS.md).

## Running the tests

Backend (about 1–2 minutes, 206 tests). The tests create their own temporary databases and never touch
`workforceos.db`; they also block all network access except your own machine.

```powershell
cd backend
.venv\Scripts\python -m pytest -q
```

Frontend lint and production build (the build also checks TypeScript):

```powershell
cd frontend
npm run lint
npm run build
```

## Resetting the demo data

```powershell
cd backend
.venv\Scripts\python -m app.seed --reset          # dry run: shows what would be deleted, deletes nothing
.venv\Scripts\python -m app.seed --reset --yes    # deletes and re-creates the two demo organizations
```

The reset only touches the two demo organizations (found by their fixed identifiers `nova-software` and
`orbit-fintech`), only works on SQLite, and does nothing without `--yes`. **Projects, tasks, evaluations and lessons
you created are deleted with it.** To keep them, copy `backend\workforceos.db` somewhere first (stop the backend
before copying).

## Security limits

This is a demo. These limits are known and accepted ([docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md) has the full
review):

1. **The login is not authentication.** The browser sends a demo user name (`X-Demo-User`). Anyone who can reach the
   API can choose any demo user. What *is* enforced: the backend decides the organization from that user (the browser
   never sends an organization id), checks the role for every manager action, and returns "not found" for other
   organizations' data. Production would need real sign-in (for example OIDC) and sessions.
2. **Run it on your own machine only.** The API has no rate limiting, and its documentation page (`/docs`) is public
   while it runs.
3. **No Content-Security-Policy yet** (Next.js needs inline scripts; a strict policy needs more work). Other security
   headers are set.
4. **Lesson redaction is pattern-based.** Keys, passwords, emails and phone numbers are removed from lessons, but free
   text could still contain personal details. Managers are warned and can archive lessons.
5. **AI agents never run code.** They can only call fixed backend functions, and sensitive ones (like requesting a
   deployment) wait for a manager. Nothing is actually deployed.
6. **SQLite** suits one machine. A real deployment would use PostgreSQL.
7. **No secrets in the repository.** `.env`, `*.db` files and virtual environments are git-ignored. Never put real
   passwords or personal data into the demo.

## Troubleshooting

| Problem | Fix |
|---|---|
| `uv`, `node` or `git` "is not recognized" | Close and reopen PowerShell after installing. Check with `uv --version` |
| `npm` "running scripts is disabled on this system" | Use `npm.cmd` instead of `npm`, or run once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| The page says it can't reach the API | Is the backend window still running? Open <http://localhost:8000/api/health> |
| `no such table` errors | Run `.venv\Scripts\python -m alembic upgrade head` in `backend\`, then `.venv\Scripts\python -m app.seed` |
| `no such column: memory_items.project_id` | The database is from an older version. **Back it up first**, then follow [docs/MIGRATIONS.md](docs/MIGRATIONS.md) |
| The dashboard is empty / "unknown user" | The demo data is missing: run `.venv\Scripts\python -m app.seed` in `backend\` |
| Pages load, but creating a project or the Memory page says "Something went wrong" | The backend is using a database from an older version (`/api/health` doesn't detect this). If you keep a separate test database, restart with its `--env-file` (see [Starting again later](#starting-again-later)); otherwise **back up** and follow [docs/MIGRATIONS.md](docs/MIGRATIONS.md) |
| Port 8000 or 3000 is already in use | Stop the other program, or use other ports (see [Other ports](#other-ports-or-a-production-build-optional)) |
| `uv sync` can't download Python | It needs internet once. Behind a proxy, set `HTTPS_PROXY` first |

## Documentation

| Document | What it explains |
|---|---|
| [docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md) | The 7-minute demo: clicks, talking points, reset and fallback |
| [docs/REHEARSAL.md](docs/REHEARSAL.md) | The full browser rehearsal: results, screenshots, problems found and fixed |
| [PROGRESS.md](PROGRESS.md) | What was built, milestone by milestone, and how it was tested |
| [docs/ALLOCATION.md](docs/ALLOCATION.md) | How people and AI agents are scored and recommended |
| [docs/AGENT_SAFETY.md](docs/AGENT_SAFETY.md) | How AI agents are limited: tools, allow lists, approvals |
| [docs/TASK_WORKFLOW.md](docs/TASK_WORKFLOW.md) | Task statuses, who may do what, reviews and rework |
| [docs/EVALUATIONS.md](docs/EVALUATIONS.md) | Evidence-based evaluations and the manager's decision |
| [docs/MEMORY.md](docs/MEMORY.md) | Organizational lessons, redaction and search |
| [docs/AI_PROVIDERS.md](docs/AI_PROVIDERS.md) | Demo AI and how real providers would be configured (not active) |
| [docs/MIGRATIONS.md](docs/MIGRATIONS.md) | Database migrations, backups and recovery |
| [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md) | Security checks, fixes and known limits |
| [.env.example](.env.example) | Every setting, with comments |

## Responsible AI notes

- Evaluations are **task-specific, evidence-based recommendations** that a manager must review. They are not
  automated employment decisions. Missing evidence is shown as **insufficient evidence**, never guessed. Output length,
  speed and hours worked are never used as quality signals.
- Recommendations explain their score and a manager approves every assignment.
- AI agents act only through fixed, permission-checked backend tools. They never run arbitrary code, and sensitive
  tools need a human's approval.
- Evaluations of people are private to managers and the person concerned; employees don't see others' evaluations or
  review activity.
