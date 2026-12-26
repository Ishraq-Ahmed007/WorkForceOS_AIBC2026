# AgentAxis AI

**A shared workspace for agencies: keep the promises made to clients, give each piece of work to the right person,
hand work over safely when someone is away, and remember why things were decided.**

Built for small Bangladeshi agencies (video, design, marketing, software). Each agency gets its own workspace, like a
Slack or Discord server: people join with an invite key and get roles with permissions. There is a Free plan and paid
plans (Pro: BDT 3,000 a month for a team of up to 15). Everything runs on free tools; no paid AI service is used.

The full plan, with the five features and the build order, is in
**[docs/AgentAxis_AI_Structure.pdf](docs/AgentAxis_AI_Structure.pdf)**.

---

## What works today

| Area | What you can do | Where |
|---|---|---|
| Front page | A public landing page that explains AgentAxis, with honest "available now / coming soon" labels and the plans; logged-in people get an **Open your workspace** button | `http://localhost:3000` |
| Accounts | Sign up, log in, change your password | **Sign up / Log in**, **Account** |
| Workspaces | Create a workspace, switch between workspaces, rename it, leave it | Left rail, **Settings** |
| Invite keys and roles | Invite people with a one-time key (`AXS-…`) that gives them roles; Admin, Manager and Member roles; custom roles on paid plans | **Settings → Members / Roles** |
| Plans | Free, Pro and Business limits; upgrade with a licence code (`LIC-…`, no online payment) | **Settings → Plan** |
| Projects and tasks | Create a project, add its tasks with the skills and hours they need | **Projects** |
| Work matching | For each task, see the 3 best-fitting people with a score, a plain explanation and the similar work they've done, plus lessons from similar jobs; then assign one (or anyone else) | Project page |
| Work profiles | Edit a person's job title, hours, availability and skills, which is what matching uses | **People** → a person → **Edit profile** (needs the manage-members permission) |
| Doing the work | Start, submit for review with a note, accept or send back with a comment | Project page, **Tasks** |
| Organizational memory | Accepted work becomes a searchable lesson in English or Bangla (no names, ratings or secrets). **Decisions** answers "why this date?" from saved records: what the client asked, what the check said, who agreed and what happened next | **Memory**, and **Why this date?** on a task |
| Audit log | Every important action in plain language, with filters | **Audit log** (needs the audit permission) |
| Agent core (API only) | A specialist can read, compute and propose an action card; a person confirms it and the Executor applies it once after rechecking current state. Runs are redacted and capped at 8 tool steps. | `/api/agent/cards`, `/api/agent/runs` |
| PromiseDesk (Inbox) | Paste a client message in English or Bangla, extract commitments with the exact source words, check skills and free hours, see the earliest realistic date, then confirm the date the client accepted, which creates the task with suggested people. The Gmail/IMAP connector is off until the owner configures an app password. | **Inbox** (needs the promises permission) |
| ChangeRelay | Paste what the client wrote next ("Move only the training to Sunday"): see which promise moves, whether the person doing it can make the new day, and what stays. Correct it, then apply or reject. Applying moves only those promises and their tasks, and memory remembers why | **Inbox**, under a message with agreed promises |
| Isolation | One workspace never sees another's data; tested on every API route | Everywhere |
| Look and feel | Light and dark theme (follows your computer, or pick one with the sun/moon button); **Ctrl+K** opens a search for pages, projects, people and actions; notifications with **Undo** where it makes sense; smooth page transitions that stop when your computer asks for reduced motion | Everywhere |

**Coming next** (see the PDF): **Handover AI** (a backup takes over with
everything they need); the local AI in more features; an MCP server.

## How it is built

```
Browser ── Next.js web app (port 3000) ── /api/* is forwarded ──► FastAPI server (port 8000) ──► SQLite file
                                                                   └─ app/modules/  one folder per area
                                                                      (projects, tasks, allocation, memory, …)
```

* **Web app:** Next.js 16, React 19, TypeScript, Tailwind CSS 4 (in `frontend/`).
* **Server:** Python 3.12, FastAPI, SQLAlchemy 2, Alembic migrations, Pydantic (in `backend/`).
* **Database:** one SQLite file, `backend/agentaxis.db`.
* **AI:** the Inbox can read messages with a free language model on your own computer (Ollama) or Google Gemini (online), see below; built-in rules
  answer when it is off, slow or wrong. Everything else is built-in rules (deterministic, offline, not a language model). The matching scores, explanations,
  lessons and search are ordinary code. Action cards give the rules one safe write path: the Executor, after a person
  confirms. Nothing paid is ever used.
* **Login:** email and password (scrypt hashes) and a secure, HTTP-only session cookie.

---

## Setup on Windows

Tested on Windows 11 in **PowerShell**. No API key is needed.

### 1. Install the tools (once)

| Tool | How to install | Check |
|---|---|---|
| Git | `winget install --id Git.Git -e` | `git --version` |
| Node.js 20.9 or newer | `winget install --id OpenJS.NodeJS.LTS -e` | `node --version` |
| uv (Python manager) | `winget install --id astral-sh.uv -e` | `uv --version` |

`uv` downloads Python 3.12 by itself. Close and reopen PowerShell after installing.

### 2. Server (first window)

```powershell
cd WorkForce_AIBC2026\backend
uv sync                                          # creates backend\.venv with all packages
.venv\Scripts\python -m alembic upgrade head     # creates backend\agentaxis.db with all tables
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

Check it at <http://localhost:8000/api/health> (it should say `"status":"ok"`).

> 🛑 **Have an older database you want to keep?** Back it up first and read [docs/MIGRATIONS.md](docs/MIGRATIONS.md):
> `alembic upgrade head` changes the structure of an existing database.

### 3. Web app (second window)

```powershell
cd WorkForce_AIBC2026\frontend
npm ci
npm run dev
```

Open <http://localhost:3000>. You'll see the AgentAxis front page. Click **Create your free workspace** (or **Get
started**), create an account, then **Create a workspace**. Your workspace's home page is
<http://localhost:3000/dashboard>; when you're logged in, the front page shows an **Open <your workspace>** button.

> If PowerShell says *"running scripts is disabled on this system"*, use `npm.cmd ci` and `npm.cmd run dev`, or run
> once: `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`.

### Optional: sample workspaces

To try the app with ready-made teams (Nova Software Inc., 15 people; Padma Creative Studio, a five-person agency):

```powershell
cd backend
.venv\Scripts\python -m app.seed --sample-password "choose-a-password"
```

Then log in as `elena@nova-software.example` (owner) or `aisha@nova-software.example` (member) with that password.
For the agency and the "Thursday request", log in as `tania@padma-creative.example` (owner).
Without `--sample-password` the sample accounts can't log in.

### Demo day: start everything with one command

From the project folder (install once first, as above):

```powershell
backend\.venv\Scripts\python start_demo.py --reset "choose-a-password"   # first run, and on the day you present
backend\.venv\Scripts\python start_demo.py                               # any later start: keeps your data
```

It starts the server and the web app, waits until both answer, opens the browser and says which AI is active. It uses its
own database (`backend\demo.db`) and takes the AI settings from `backend\.env`. Ctrl+C stops both.

### Local AI for the Inbox (optional)

1. Install Ollama from <https://ollama.com>, then download the model (2.5 GB):
   `ollama pull qwen3:4b-instruct` (not `qwen3:4b`, which "thinks" first and is much slower).
2. See how it does on eight sample messages, and how long it takes on your computer:

   ```powershell
   cd backend
   .venv\Scripts\python -m app.modules.promisedesk.check_ai
   ```
3. Turn it on: `$env:LLM_PROVIDER="ollama"` before starting the server, or `LLM_PROVIDER=ollama` in `backend\.env`.

The top bar says **Local AI** when it is active. The model only points at the client's words: code checks that they are
really in the message, works out the dates and checks the team's hours, and a person confirms every date.

### Google Gemini instead (optional, online)

Google's free plan is faster and needs no download, but it needs the internet and **sends client messages to Google**,
which may use them to improve its products. Emails, phone numbers and passwords are hidden first; names are not. Use
made-up messages only.

1. Create a key at <https://aistudio.google.com/apikey>.
2. In `backend`, copy `..\.env.example` to `.env`, then set `LLM_PROVIDER=gemini` and `GEMINI_API_KEY=<your key>`.
   `.env` is git-ignored. Never put the key anywhere else.
3. Run `.venv\Scripts\python -m app.modules.promisedesk.check_ai`, then restart the server. The top bar says **Gemini AI**.

If the internet or the free limit runs out, the built-in rules answer and the screen says why.

### Settings (optional)

The defaults work without a settings file. To change them, copy [.env.example](.env.example) to `backend\.env` and
edit the copy (it is git-ignored). If the server runs somewhere other than `http://localhost:8000`, put
`API_URL=<address>` in `frontend\.env.local`.

---

## A short tour

1. **Projects → New project.** Give it a name, an optional description and deadline.
2. **Add task.** Name the work, pick the skills it needs and the hours. The people who fit best appear under the task,
   each with a score and the reason. (Without skills nobody can be suggested, and you choose the person yourself.)
3. Click **Assign** next to a person, or choose anyone else under *Or assign someone else* (you can say why).
   Suggestions never assign anyone by themselves.
4. The person (or a manager on their behalf) clicks **Start work**, then **Submit for review** with a note.
5. A reviewer picks a star rating and clicks **Accept work** (optionally with a lesson learned) or **Send back for rework**
   with a comment. Ratings are visible only to reviewers and the person concerned.
6. Accepted work becomes a lesson in **Memory**. Every step is in the **Audit log**.

Tip: press **Ctrl+K** (⌘K on a Mac) on any page to jump to a page, project or person, or press **G** then a letter
(**H** home, **I** inbox, **P** projects, **T** tasks, **E** people, **M** memory, **A** audit log, **S** settings).

## Running the checks

```powershell
cd backend
.venv\Scripts\python -m pytest -q        # 266 tests, about 2 minutes; temporary databases, no network
```

```powershell
cd frontend
npm run lint
npm run build                             # also checks TypeScript
```

## Plans and licence codes

Limits live in `backend/app/modules/plans/catalog.py`. There is no online payment: the operator issues a licence code
and the workspace owner enters it in **Settings → Plan**.

```powershell
cd backend
.venv\Scripts\python -m app.modules.plans.licences issue --plan pro --months 1 --note "Dhaka Pixel Studio"
.venv\Scripts\python -m app.modules.plans.licences list
```

## Resetting the sample workspaces

```powershell
cd backend
.venv\Scripts\python -m app.seed --reset          # dry run: shows what would be deleted
.venv\Scripts\python -m app.seed --reset --yes    # deletes and re-creates the three sample workspaces
```

**Reset on the day you present:** the agency's trainer is booked relative to the day of the reset.

Only the three sample workspaces are touched; your own workspaces are never changed. Projects, tasks and lessons in the
sample workspaces are deleted with the reset.

## Security notes

* The server decides the workspace from the login session; the browser never sends a workspace id. Every API route is
  tested so that another workspace gets "not found".
* Passwords are stored as scrypt hashes, session tokens and invite keys only as hashes. Log-in and joining are
  rate-limited. Requests from other websites can't use the login cookie.
* Run it on your own machine or behind HTTPS (`COOKIE_SECURE=true`). SQLite suits one machine; a larger deployment
  would use PostgreSQL.
* Lesson redaction is pattern-based: keys, passwords, emails and phone numbers are removed, but free text could still
  contain personal details. Lessons can be archived.
* `.env`, `*.db` files and virtual environments are git-ignored. Never commit them.

More in [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md).

## Troubleshooting

| Problem | Fix |
|---|---|
| `uv`, `node` or `git` "is not recognized" | Close and reopen PowerShell after installing |
| `npm` "running scripts is disabled" | Use `npm.cmd`, or `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` |
| The page says it can't reach the server | Is the server window still running? Open <http://localhost:8000/api/health> |
| `[Errno 10048]` when starting the server | Something already uses port 8000 (often an older server window). Close it, or use `--port 8001` and set `API_URL` |
| `no such table` / `no such column` | Run `.venv\Scripts\python -m alembic upgrade head` in `backend\` (back up an older database first) |

## Documentation

| Document | What it explains |
|---|---|
| [docs/AgentAxis_AI_Structure.pdf](docs/AgentAxis_AI_Structure.pdf) | The product structure, features, data model, screens and build order |
| [PROGRESS.md](PROGRESS.md) | What was built, step by step, and how it was tested |
| [docs/ALLOCATION.md](docs/ALLOCATION.md) | How people are scored and suggested for a task |
| [docs/TASK_WORKFLOW.md](docs/TASK_WORKFLOW.md) | Task statuses, assigning, who may do what, reviews and rework |
| [docs/MEMORY.md](docs/MEMORY.md) | Organizational lessons, redaction and search |
| [docs/MIGRATIONS.md](docs/MIGRATIONS.md) | Database migrations, backups and recovery |
| [docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md) | Security checks, fixes and known limits |
| [.env.example](.env.example) | Every setting, with comments |
