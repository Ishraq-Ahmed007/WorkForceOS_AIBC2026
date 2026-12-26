# WorkforceOS → AgentAxis AI: Progress Log

_Last updated: 2026-12-26 (ChangeRelay; matching and memory polished; one-command demo start)_

## Current status
**The project is AgentAxis AI, a real product (not a demo) for agencies and small teams.** It follows the owner's
proposal: PromiseDesk (commitments from client messages), work matching (suggest a free person with similar past work,
they accept, a specialist reviews), ChangeRelay (what else a change affects), Handover AI (a backup gets everything and
confirms ownership) and organizational memory (answers that link to records). The full structure and build order are
in **[docs/AgentAxis_AI_Structure.pdf](docs/AgentAxis_AI_Structure.pdf)** (source:
[docs/structure/AgentAxis_AI_Structure.html](docs/structure/AgentAxis_AI_Structure.html)).

| AgentAxis milestone | Status |
|---|---|
| P1/P2 backend: accounts, sessions, workspaces, invite keys, roles and permissions, plans, licence codes (`8bcfc96`) | ✅ Done |
| P4 frontend: log in, sign up, welcome (join or create), account, Settings (workspace, members and invites, roles, plan), workspace switcher, permission-based pages (`143d5a2`) | ✅ Done, browser-tested |
| R1 clean-up: remove the WorkforceOS parts that don't fit the proposal; projects take tasks added by hand until PromiseDesk lands (`ebb0111`), then every AI-agent leftover | ✅ Done, browser-tested; `agentaxis.db` upgraded |
| R2 step 1: public landing page at `/` (animated, honest feature labels, plans); the workspace home moves to `/dashboard` | ✅ Done, browser-tested |
| R2 rest: design system and motion across the app, page transitions, command palette, dark mode, toasts (`a5d4cd2`) | ✅ Done, browser-tested |
| R3 agent core: runs, one tool registry, action cards and the Executor (API only, no UI yet) | ✅ Done |
| R3 PromiseDesk: clients, client messages, commitments, dates and the Gmail/IMAP connector | ✅ Done |
| R6 ChangeRelay: a client's follow-up message, preview, apply or reject | ✅ Done, browser-tested (not yet with a real Gemini key) |
| Still to do (Handover AI, Data section, RAG, assistant chat): see the structure PDF | ⏳ Next |

### R3 agent core (2026-12-14)
The safe write path from the structure PDF now exists as an API. No language model is used.

- New module `backend/app/modules/assistant/`: `models.py` (`agent_runs`, `agent_run_steps`, `action_cards`),
  `schemas.py`, `tools.py`, `service.py`, `executor.py`, `router.py`.
- One tool registry declares four kinds: `read`, `compute`, `propose`, `commit`. Models, specialists and MCP clients
  get `registry().for_actor(...)`, which never contains a commit tool. The only commit tool is `apply_card`, reachable
  only through the Executor. A test checks no model/MCP actor can reach it.
- A specialist opens a run, records at most eight tool steps, and stores a validated action card with a redacted
  summary, payload and citations, plus a plain explanation and links to the records it used. Ninth step: the run is
  marked `limited` and stops with a plain message. Card status: `proposed → confirmed → applied`, with `rejected`,
  `expired` and `failed` for the other endings. Applying twice is harmless and writes one audit entry.
- A person with the card's permission confirms it. The Executor then rechecks workspace, permission, expiry, claim
  lock and current task state before calling the existing task assignment workflow. A stale card fails with
  "Nothing was saved" and is marked `failed` in the run log; no workspace data changes.
- AI actions per month are counted through `UsageCounter` with defaults Free 50, Pro 2,000, Business 10,000
  (settings in `.env.example`). Exhaustion is not an error: the card says built-in rules were used. Those defaults are
  still open for the owner to change.
- New API: `GET /api/agent/cards`, `GET /api/agent/runs` (both need `audit.view`),
  `POST /api/agent/cards/{id}/confirm`, `/reject`, `/apply`. No frontend yet.
- Migration `777f3bc284d9` adds the three tables. It was tested on a throwaway database with upgrade,
  `alembic check`, downgrade and upgrade again. `backend/agentaxis.db` was not touched.
- Checks: 170 backend tests pass (including 29 new agent-core/security-sweep tests). Frontend lint, TypeScript check
  and production build pass.

### R3 PromiseDesk (2026-12-14)
PromiseDesk now keeps the client message as the source of truth and checks a promised date against saved skills and open
task hours. The first connector is read-only Gmail/IMAP; no frontend yet.

- New module `backend/app/modules/promisedesk/`: `models.py` (`promisedesk_clients`, `promisedesk_requests`,
  `promisedesk_commitments`), `extraction.py`, `feasibility.py`, `imap.py`, `service.py`, `router.py`, `schemas.py`.
- Deterministic extraction finds commitments, exact source phrases and offsets, requested dates (including Bangla
  weekdays) and likely skills. It records an AI allowance fallback in plain language when the monthly limit is used up.
- Feasibility uses `EmployeeSkill` and open `Task` hours only. It names a candidate when the date works, or explains the
  conflict and gives the earliest realistic working date. The Thursday example now yields a demo on Thursday and a
  trainer conflict showing Friday.
- New permissions `clients.manage` and `promises.manage`, added to the Manager role and backfilled by the migration.
  New API: `GET/POST /api/promisedesk/clients`, `GET/POST /api/promisedesk/requests`,
  `GET /api/promisedesk/commitments`, `POST /api/promisedesk/commitments/{id}/confirm`, `/decline` and
  `POST /api/promisedesk/imap/sync`.
- IMAP settings live in `.env.example`; the connector is off until `IMAP_ENABLED=true` and a Gmail app password are
  set. Tests inject a parser result, so no test opens a socket and no real client message is committed.
- Migration `1a396a16c7e6` adds the tables and backfills Manager permissions. It was tested on a throwaway database
  with upgrade, `alembic check`, downgrade and upgrade again. `backend/agentaxis.db` was not touched.

### R3 PromiseDesk fixes for the demo (2026-12-25)
Running PromiseDesk on the sample data showed that the "Thursday request" didn't work outside its own test.
- **Dates:** each commitment keeps its own date ("demo by Thursday and training by Sunday" used to save Thursday twice).
  A shared date is borrowed only inside one sentence, and the explanation says so. "5 January" and "৫ জানুয়ারি" are read.
- **Bangla:** a short Bangla commitment that contains a date is no longer dropped. Greetings are not commitments.
- **Feasibility** counts working days up to the date (the arrival day isn't counted), not just weekly hours, and one
  person's hours aren't promised twice in one message. New setting `WEEKEND_DAYS` (default `saturday,sunday`).
- **Confirming** a commitment creates its task (unassigned, with suggestions) in one project per message. A date before the
  message is refused, and a second confirmation gets a conflict.
- **Sample agency:** Padma Creative Studio (`creative_agency.yaml`), five people and two projects. On a fresh reset the
  Thursday request shows the demo on Thursday and the trainer free on Friday.
- Migration `4c1d7e92ab30` links requests to projects and commitments to tasks; tested on a throwaway database with
  upgrade, `alembic check`, downgrade and upgrade. `backend/agentaxis.db` was not touched.
- Checks: 185 backend tests pass.

### R3 Inbox screen (2026-12-25)
- New page `/inbox` (menu, Ctrl+K, G then I; needs `promises.manage`, and `clients.manage` to paste a message): paste a
  message, see each promise next to the client's own highlighted words, the requested and earliest realistic dates, who
  could do it and any conflict; then confirm the date the client accepted, or decline with a reason.
- **Fixed:** due dates were shown one day late in Bangladesh (they are stored as the end of the day in UTC). They are now
  read as calendar days on the project pages.
- **Fixed:** a Bangla greeting, or a greeting after an emoji, was read as a promise.
- The landing page now labels PromiseDesk "Available now".
- Checks: 185 backend tests, frontend lint, TypeScript and the production build pass. Real Chrome (headless, scripted) on
  a throwaway database, in the Dhaka time zone: 17 of 17 checks, no console errors (Thursday request, both confirmations,
  due dates, Bangla with emoji, declining, a member without access, dark theme, phone width).

### R4 local AI for the Inbox (2026-12-25)
- `LLM_PROVIDER=ollama` lets a language model on this computer read client messages (`app/ai/providers/ollama.py`,
  `promisedesk/ai_extraction.py`). Default model `qwen3:4b-instruct`. Only a server on this computer is accepted.
- **AI proposes, code checks, people decide:** the model returns a title, the client's exact words, the date words and one
  skill. Code refuses words that aren't in the message, works out dates and hours itself, and saves drafts only.
- One retry for a wrong answer, none for a slow one; then the built-in rules answer and the screen says why. The model is
  asked before anything is written, so it never locks the database. Every call is in the run log, without the message.
- `python -m app.modules.promisedesk.check_ai` scores the model against the rules on eight made-up messages.
- The web app now waits up to 150 seconds for the server (the default of 30 is too short for a slow model).
- Migration `8e5b20f4c1a7` (`promisedesk_requests.ai_model`); tested with upgrade, check, downgrade, upgrade.
- Checks: 203 backend tests, lint and build pass; 8 browser checks against a stand-in for Ollama (a 35-second answer, and
  Ollama switched off). **Not done: a run with the real model.** It must be tried on the presenting laptop.
- Not in this step: embeddings, the search index and RAG.

### Google Gemini as an online option (2026-12-25)
- **Decision (Jhilik):** use Gemini's free plan for the congress demo. This departs from "free and local, on the agency's
  own computer" in the structure PDF, so it is opt-in and off by default. The team should confirm it.
- `LLM_PROVIDER=gemini` and `GEMINI_API_KEY` in `backend/.env` (`app/ai/providers/gemini.py`, default model
  `gemini-3.5-flash-lite`). Same checks as the local model. Emails, phone numbers, passwords and keys are hidden before a
  message is sent; the Inbox says that it goes to Google.
- No internet, a refused key, the free limit or no answer in 20 seconds: the built-in rules answer and the screen says why.
- Checks: 217 backend tests against a fake Google server; lint and build pass. **Not done: a run with a real key.**

### ChangeRelay (2026-12-26, R6)
- In the Inbox, under a message with agreed promises: paste the client's follow-up, see which promises move and which stay,
  correct any day, then apply or reject. A preview changes nothing. Applying moves only the listed promises and their
  tasks, in one transaction; if one is wrong, nothing is saved.
- Reading: Gemini or Ollama when set up, otherwise built-in rules (English and Bangla). The model only says which promise
  and which words; code checks the words are in the message and works out the day.
- A weekday means the first one after the day already agreed (training on Friday 1 January, "Sunday" = 3 January). The
  preview says so, and the day can be changed.
- The new day is checked for the person already doing the task, without counting the task's own hours twice.
- A preview is refused if a date changed since it was made; finished work can't move; a new preview replaces an open one.
- "Why this date?" now includes what the client asked later and who moved it. Audit: `promise.change_received`,
  `promise.date_changed`, `promise.change_rejected`.
- Code: `promisedesk/change_reading.py`, `promisedesk/changes.py`, `components/change-relay.tsx`. Migration `a3f61c08d5e2`
  (new table only), tested with upgrade, check, downgrade, upgrade.
- Checks: 266 backend tests, lint, TypeScript and build pass; 12 of 12 browser checks on a throwaway database with the
  built-in rules. **Not done: a change message read by the real Gemini.**
- Not included: changes to scope or price, only dates; calendar bookings (they don't exist yet).

### Matching and memory polish (2026-12-26, parts of R5 and R9)
- **Matching:** each suggested person shows similar accepted work (never how it was rated; it doesn't change the score),
  and open tasks show what reviewers wrote after similar jobs. The "below the top candidate" number now matches the
  scores on screen.
- **Work profiles:** `PATCH /api/employees/{id}` and an Edit profile form (`members.manage`). New workspaces can now add
  skills, so they get suggestions and date checks; before, only the sample teams could.
- **Decisions:** `GET /api/memory/decisions` (`promises.manage`) answers "why this date?" from saved records only, on the
  Memory page and beside each task. Ratings, comments and reasons for choosing a person are never included.
- Memory search understands Bangla words. The sample agency starts with finished work and three lessons (after a reset).
- `start_demo.py` starts the server and web app with one command (tested on Linux, not yet on Windows).
- No migration. Checks: 235 backend tests, lint, TypeScript and build pass; 14 of 14 browser checks on a throwaway database.
- Known: the app counts days in UTC, so between midnight and 6 am in Bangladesh "today" is still yesterday.
- Still open from R5 and R9: accepting or declining an assignment, AI drafts, bookings, suggestions labelled in memory.

### R1 clean-up (2026-12-13)
**Removed, because the proposal has no place for them** (all still in git history, e.g. commit `143d5a2`):
- AI agents as task owners: the agents module, agent runs, the agent tools and runner, and the "AI agents" page.
- Manager approval requests for sensitive agent tools (the approvals module).
- Automatic evaluations of people (the evaluations module and page). Reviews (rating, comment, accept or send back) stay.
- The keyword/template "planner" that turned a goal into tasks, and the project pipeline stages. PromiseDesk will
  create work from client messages instead; until then a manager adds tasks by hand.
- Paid AI provider settings (OpenAI and others). Only the free, offline Demo provider remains; local Ollama comes later.
- Demo-only documents: DEMO_SCRIPT, REHEARSAL (and its screenshots), AGENT_SAFETY, EVALUATIONS, AI_PROVIDERS and the
  old AGENTAXIS_ROADMAP (replaced by the structure PDF).

**The new flow:** create a project (name, deadline, what it is about) → add tasks (hours, priority, due date, skills
from the workspace's list) → the app suggests the best three people for each open task → a manager assigns the best
fit or someone else (with an optional reason; the audit log marks it "not the top suggestion") → the person starts and
submits → a reviewer accepts or sends it back → an accepted task can become a lesson in memory. A project is completed
when all its tasks are accepted.

**New API:** `POST /api/projects` (name, description, deadline), `POST /api/projects/{id}/tasks`,
`POST /api/tasks/{id}/assign` (safe against two managers assigning at once). Removed: plan, approve, run-agent,
agents and evaluations routes.

**Database:** new migration `2a88c9ab2354` (after `10ba21cede44`). It moves any task owned by an AI agent back to
"unassigned", deletes agent suggestions, drops the agent, agent-run, approval and evaluation tables, renames a
project's `goal_text` to `description`, drops `pipeline_stage`, and removes the "evaluations.manage" permission from
roles. It was tested on copies (upgrade, `alembic check`, downgrade, upgrade again).

**Checks:**
- 161 backend tests pass (was 239: the agent, approval, evaluation and planner tests went with their code). No warnings.
- Frontend lint, TypeScript check and production build pass (19 routes).
- Real Chrome (headless, scripted) on a throwaway database: 16 of 16 checks passed — dashboard tiles and review
  queue, creating a project, adding two tasks with suggestions, assigning the best fit, assigning someone else as an
  override, the person starting and submitting, an Employee's limits, the reviewer accepting with a lesson, the task
  board, memory search, the removed pages gone from the menu and `/agents` answering 404. No browser or server errors.

**Follow-up the same day: AI agents removed from everywhere** (the owner: "those agents should be deleted from
everywhere"):
- New migration `6636efff6c52` deletes what agents left behind (documents written by agents, audit entries made by
  agents, about agent runs or assigning a task to an agent, lessons learned from agent work) and drops the columns
  that said "person or AI agent" (`tasks.assignee_type`, `assignment_proposals.candidate_type`,
  `task_artifacts.produced_by_type`). The API no longer returns those fields. Covered by a new migration test.
- The matching engine's candidates have no "type" any more (only people exist).
- Lessons no longer have the "What was delivered" and "Feedback" sections (they only ever held agents' documents and
  feedback), and task documents have one kind, the completion note (the agents' spec / test plan kinds are gone).
- The structure PDF now records the owner's confirmation (section 7) and marks R1 done.
- **`backend/agentaxis.db` was upgraded to `6636efff6c52` with the owner's approval** (backup first:
  `backend/agentaxis.backup-before-r1.db`, made with SQLite's backup API, same rows, integrity ok; rehearsed on a copy
  with upgrade, `alembic check`, downgrade and upgrade). The 4 starter AI agents are gone; the account, workspace,
  roles, skills and departments are unchanged, and no stored text mentions an agent any more. (The `user_agent`
  column of login sessions is the browser's name, not an AI agent.) The backend was running during the upgrade (it
  is the owner's process, not stopped); it must be restarted to use the new code.
- Checks: 162 backend tests pass; frontend lint, TypeScript check and production build pass. The browser checks were
  not re-run for this follow-up: the frontend only lost three unused type fields (the TypeScript check confirms
  nothing used them).

### R2 step 1: the landing page (2026-12-13)
The owner asked why `localhost:3000` opened straight into their workspace instead of an AgentAxis page.
- `/` is now a public landing page: an animated hero with a looping product story (a client message is typed, its
  promises are picked out, the best person is suggested and accepts), a trust strip, the five features with honest
  labels (Work matching "Available now", Organizational memory "Partly available", PromiseDesk, ChangeRelay and
  Handover AI "Coming soon"), how it works, a Handover AI preview, the three plans (same numbers as
  `backend/app/modules/plans/catalog.py`) and a closing call to action. Logged-in visitors get "Open <workspace>"
  buttons instead of "Get started / Log in".
- The workspace home moved from `/` to `/dashboard`; logging in, switching workspace and finishing the welcome step
  go there, and the sidebar's "AgentAxis AI" link returns to the landing page.
- The app pages moved into a Next.js route group (`src/app/(app)/`, same addresses) whose layout holds the app shell,
  so the landing page is rendered ahead of time and never waits for the login check.
- Motion is CSS-only (no new packages): fade-ups, scroll reveals, floating light blobs, a shimmering gradient
  headline, pointer-following glow on cards. Everything stops for "reduce motion"; the looping demo is hidden from
  screen readers, which get one sentence describing it instead.
- Checks: frontend lint, TypeScript check and production build pass (20 routes). Real Chrome on the owner's running
  site as a logged-out visitor (read-only): page loads, all sections reveal, no sideways scrolling on a phone,
  `/dashboard` sends logged-out visitors to log in; only the expected "not logged in" answers in the console. On a
  throwaway database: 21 of 21 checks (the 16 R1 checks plus logging in landing on `/dashboard`, the Home link,
  three "Open Nova Software Inc." buttons for a member, no sign-up button for a member, and the hero button opening
  the dashboard). The build was returned to the default backend address afterwards.

### R2 rest: the whole app redesigned (2026-12-14)
The landing page's look now runs through every page of the app. No new packages: only what React and Next.js
already include.
- **Design system** (`frontend/src/components/ui.tsx`, `src/app/globals.css`): colours for light and dark, cards,
  badges, buttons with a loading state, stat tiles whose numbers count up, progress rings and bars, avatars with
  initials, skeleton loading, empty and error states, notices, a two- or three-way switch, tables. Icons are
  hand-drawn SVG in `components/icons.tsx` (no icon package).
- **Dark mode:** follows the computer's setting until someone picks light or dark with the sun/moon button. The choice
  is remembered on that device and applied before the page paints, so a dark page never flashes white.
- **Command palette:** Ctrl+K (⌘K on a Mac) or "/" opens it on any page: go to a page, open a project or person by
  name, create a project, invite someone, switch workspace or theme, log out. "G then H/P/T/E/M/A/S" jumps straight
  to Home, Projects, Tasks, People, Memory, Audit log or Settings.
- **Notifications** (bottom right) after every action. Archiving or restoring a lesson and creating an invite key can
  be undone from the notification. Removing a member or a role and leaving a workspace ask first, in a dialog where
  Cancel is the default.
- **Motion:** pages slide in and out (forwards or backwards), project and person names glide from the list into the
  page header, the active menu item and the settings tab underline glide to their new place, and task cards move
  between columns on the board at once (the server then confirms). It uses the browser's built-in view transitions
  through React, and all of it stops for "reduce motion".
- **New app frame:** a workspace rail (switch workspaces), a sidebar grouped into Work, Team and Workspace, a top bar
  with search and the theme button, and a phone menu. Log in, sign up and welcome use a split screen with the product
  story. Settings has one shared header and tabs (`src/app/(app)/settings/layout.tsx`).
- **Every page restyled:** dashboard (with a getting-started checklist), projects as cards with progress, the project
  page, the task board, people and profiles, memory, audit log, account and the four settings tabs.
- **Fixed while testing:**
  - A task added without skills now says plainly that nobody can be suggested. Before, it said the best-fitting
    people were suggested below it, and then that nobody had "these skills".
  - The add-task form explains that people are matched by skills.
  - The board's review form now fits its narrow column, and the "All tasks / My tasks" switch no longer wraps.
  - One harmless browser message is no longer reported as an error. It appears when a page animation is cancelled
    because the window changed size; newer Chrome words it differently from what React expects
    (`src/lib/transition-guard.ts`).
- **Checks:**
  - Frontend lint and TypeScript check are clean, and the production build passes (20 routes).
  - Real Chrome (headless, scripted) on a throwaway database: 45 of 45 checks, with no console errors.
    - Dashboard: greeting and stats. Dark mode turns on, survives a reload and switches back to light.
    - Ctrl+K goes to Tasks; G then P goes to Projects; New project from the palette.
    - Creating a project and a task shows notifications. The best fit is suggested and assigned, and a skill-less
      task shows its message.
    - Task board: start, submit, then a 4-star review with a lesson, with the card moving column at each step.
    - The lesson is in memory; archiving it is undone with Undo.
    - An invite key is created and copied. The remove-member dialog has Cancel focused, and Esc cancels.
    - Settings tabs work, and the people list opens a profile.
    - An employee sees no audit log, starts on their own tasks and can't start others' work.
    - The phone menu works, and "reduce motion" turns the animations off.
  - The build was returned to the default backend address afterwards. The backend is unchanged (162 tests passed on
    2026-12-13).

### Earlier: AgentAxis P1/P2 and P4
- P4 was tested in real Chrome (headless, scripted) against a throwaway database: 26 checks covering sign-up, creating a
  workspace, a one-time invite key, joining with it (also typed in lower case), a used key being refused, role limits
  (a Manager can't grant Admin), renaming a role on Free, applying a licence code (and refusing it a second time),
  a custom role on Pro, giving it to a member, a wrong password, returning to the page asked for after logging in, and
  the audit log entries. No browser errors and no server errors.
- **The app uses a new database, `backend/agentaxis.db`** (created 2026-12-13, at revision `10ba21cede44`).
  The old `workforceos.db` (`f0a4e7665e0b`) and `workforceos.browser-test.db` (`9bad84e2455e`) were not touched and
  **won't work with the current code** (they predate accounts). They and their backups were deleted on 2026-12-13 with the owner's approval.

### Earlier: the WorkforceOS demo (Day 1–3)
> This section and the ones below are the history of the old demo. Some of what they describe (AI agents, approvals,
> evaluations, the planner) was removed in R1, and links to removed documents (DEMO_SCRIPT, REHEARSAL, AI_PROVIDERS,
> AGENT_SAFETY, EVALUATIONS, AGENTAXIS_ROADMAP) now only work in git history (commit `143d5a2`).

**Day 3, M13 (full rehearsal) is complete. All 9 demo-script steps and the extra Manager, Employee and AI-agent checks passed in the browser on a freshly reset browser-test copy; no application bugs were found. Six script wording problems were fixed and re-tested ([docs/REHEARSAL.md](docs/REHEARSAL.md)). The browser-test copy is freshly reset and ready; its pre-rehearsal backup is kept.**

**Release-readiness review (2026-11-18):** ready for a presenter-led **prototype** demo once the presenter has done one timed rehearsal; **not production-ready**. The review found two critical documentation problems, both now fixed (documentation only): the demo's start/restart commands lacked `--env-file browser-test.env` (on this machine they started the backend on the un-migrated original, so the demo would fail at step 1), and this file told readers to copy the original over the test copy.

**On GitHub since 2026-11-18:** <https://github.com/Ishraq-Ahmed007/WorkForceOS_AIBC2026> (`main`). The history was scanned for secrets before pushing; databases and `.env` files are not in the repository.

> _History: the old databases mentioned in this section were deleted on 2026-12-13 with the owner's approval._
>
> ⚠️ **The original `backend/workforceos.db` was still at revision `f0a4e7665e0b`** and has not been migrated (owner approval pending). The code now expects `9bad84e2455e`, so run the app against the browser-test copy until the original is migrated. See [docs/MIGRATIONS.md](docs/MIGRATIONS.md).
- Day 1 delivered the backend (foundation, schema, seed, safe reset, read APIs) and the first frontend pages.
- M1 added a provider-independent AI layer that runs fully offline in Demo AI mode.
- M2 turns a manager's goal into a saved project with **unassigned** tasks, using keyword/template matching that is clearly labelled as not a language model.
- M3 recommends the top 3 people or AI agents per task, with a normalized, deterministic, documented score and a plain-language explanation. **Nothing is assigned until a manager approves.**
- M4 adds the approval step (approve, override with a reason, or reject) as one transaction that is safe against duplicate submissions, plus the Projects pages in the frontend.
- M5 lets an approved AI agent do its task through permission-checked tools: it saves a text document and hands the task to review. Sensitive tools are never executed; they wait for a manager's decision.
- M6 lets people start and submit their tasks, and lets managers review everyone's work (rating, comment, accept or send back). It adds a task board, and a project is marked completed when all its tasks are accepted.
- M7 creates a task-specific, evidence-based evaluation whenever work is accepted. Each dimension cites its evidence or says "insufficient evidence"; a manager accepts, adjusts or dismisses it. Evaluations of people are private to managers and the person.
- M8 turns accepted work into organizational lessons (one per task, enforced by the database), searchable with filters, organization-scoped, and used by AI agents in later tasks.
- M9 adds a managers-only, read-only audit log page with plain-language entries and filters, and keeps private evaluation and review activity out of employees' dashboard feed.
- M10 sweeps every API route for organization isolation and permissions, hardens CORS, headers, error handling and input limits, and finds no vulnerable dependencies ([docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md)).
- M11 rewrites the [README](README.md) (Windows setup, Demo AI mode, security limits, troubleshooting, docs index), adds [docs/AI_PROVIDERS.md](docs/AI_PROVIDERS.md) (how real providers would be configured; not activated), checks every documentation link, and verifies the setup from a fresh clone.
- M13 rehearses the whole script in the browser (real clicks and typing; isolation checked by script), with screenshots in [docs/rehearsal/](docs/rehearsal/) and the report in [docs/REHEARSAL.md](docs/REHEARSAL.md).
- M12 adds the [demo script](docs/DEMO_SCRIPT.md): 8 core steps plus opening and close in about 7 minutes, with clicks, talking points, expected results, a setup checklist, safe reset instructions, a fallback plan and likely questions.
- 206 backend tests pass. The frontend lint, TypeScript check and production build pass.

| Area | Status |
|---|---|
| Backend foundation (FastAPI, settings, DB, tenant context, audit) | ✅ Done |
| Database schema (17 tables, Alembic migrations) | ✅ Done |
| Industry package (`software_company.yaml`) + seed | ✅ Done |
| Safe demo reset (dry run, `--yes`, demo orgs only, SQLite only) | ✅ Done |
| Read APIs (dashboard, orgs, employees, agents) | ✅ Done |
| Frontend: shell, user switcher, dashboard, employees, profile, agents | ✅ Done |
| Day 2 M1: AI provider layer (Demo provider, factory, validation + fallback) | ✅ Done |
| Day 2 M2: workforce planner (goal → tasks), projects API | ✅ Done |
| Day 2 M3: allocation engine (explainable scoring) | ✅ Done |
| Day 2 M4: manager approval + projects UI | ✅ Done |
| Day 2 M5: AI agent execution (permission-checked tools, saved artifacts, sensitive-tool approval) | ✅ Done |
| Day 2 M6: task workflow, manager reviews, task board, project completion | ✅ Done |
| Day 3 M7: evidence-based evaluations with manager review | ✅ Done |
| Day 3 M8: organizational memory (lessons, search, agents learn) + migration `9bad84e2455e` | ✅ Done |
| Migrate the original `workforceos.db` to `9bad84e2455e` | 🗑️ Not needed: the old database was deleted (2026-12-13, owner approved) |
| Day 3 M9: audit log page (managers only) + private activity hidden from employees | ✅ Done |
| Day 3 M10: security, isolation, permissions and error-handling review | ✅ Done |
| Day 3 M11: README (Windows setup), AI providers doc, link check, fresh-clone test | ✅ Done |
| Day 3 M12: demo script (verified on a fresh throwaway database) | ✅ Done |
| Day 3 M13: full browser rehearsal, script fixes, screenshots | ✅ Done |
| Fallback screen recording + timed human rehearsal | ⏳ Presenter (can't be done by the assistant) |
| Delete `workforceos.browser-test.before-rehearsal.db` | ✅ Deleted 2026-12-13 with the other old databases (owner approved) |
| Real LLM provider integration | 🔒 Needs explicit owner approval (no paid/external calls until then) |

## Completed features
- **Backend foundation**: FastAPI app, `/api/health`, `/api/me`. The organization is resolved on the backend from the `X-Demo-User` header (demo security only). Includes scoping helpers (`scoped_select`, `get_scoped_or_404`), `require_manager` and an audit-log service.
- **Database**: SQLAlchemy 2.0 models with portable types. Every tenant table has an indexed `org_id`. Three Alembic migrations: the initial schema, the organization `slug`, and the memory lesson fields (`9bad84e2455e`, Day 3 M8; see [docs/MIGRATIONS.md](docs/MIGRATIONS.md)).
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
- **AI provider layer (Day 2 M1)** in `backend/app/ai/`:
  - `providers/base.py`: the `LLMProvider` interface and `AIRequest` (task name, prompt, structured context).
  - `providers/demo.py`: **`DemoProvider`**. It is deterministic, offline and **rule/template-based, not a language model**. Features register handlers per task with `@demo_handler("task_name")`.
  - `providers/llm.py`: `AnthropicProvider` and `OpenAICompatProvider` are registered but **deliberately refuse to run** in this phase. No network code exists.
  - `service.py`:
    - `resolve_provider(settings)` always selects Demo in this phase and states why: the key isn't set, the configuration is incomplete, the provider name is unknown, or "real LLM integration is not enabled (requires explicit approval)". Live providers stay off via `LIVE_PROVIDERS_ENABLED = False`.
    - `AIService.generate(request, schema)` validates every output against a Pydantic schema. A real provider gets one retry, then falls back to Demo with `fallback_reason` recorded. Invalid Demo output raises `AIUnavailable` instead of being used.
  - **API keys** are `SecretStr`, so they're hidden in logs, reprs and errors, and they come only from environment variables or `backend/.env`.
  - **`GET /api/ai/status`** (also inside `/api/health` and `/api/me`): configured provider, active provider, mode and the reason. It never includes keys or URLs.
  - **Bug fixed:** "Demo AI mode" used to be decided by `LLM_PROVIDER == "demo"`, so `LLM_PROVIDER=anthropic` without a key would have falsely claimed real AI. It now uses the resolved status everywhere (`/api/me`, `/api/health`, dashboard).
  - **Frontend:** the "Demo AI mode" badge tooltip says the output is "Rule/template-based, not a language model" and gives the reason.
- **Workforce planner + projects API (Day 2 M2):**
  - **`app/ai/planner.py`** proposes a plan and never touches the database. In Demo AI mode it uses **keyword/template matching, not a language model**:
    1. The goal is split into lowercase words, plus singular forms ("apis" → "api").
    2. Templates without keywords are always included: requirements, test plan, documentation.
    3. Templates are included when at least one of their keywords appears as a **whole word** ("rapid" doesn't match "api", "guide" doesn't match "ui").
    4. Templates needing a skill the organization doesn't define are skipped. If nothing fits, the result is a clear error.
    5. YAML order, hours, priority and skills are kept.
    - Example: "customer feedback portal with login and analytics" matches the keywords `analytics`, `login`, `portal` and produces 9 tasks.
  - **Validation of every plan:**
    - schema checks: 1–12 tasks, unique titles, hours between 0 and 80, a priority of low/medium/high, 1–6 skills
    - every skill must exist in the organization, with names normalized to its spelling
  - **Provenance** (`provider`, `mode`, `method`, `label`, `matched_keywords`, `attempts`, `fallback_reason`) is derived from the provider actually used, never from model output. It's stored in the `project.planned` audit entry and returned with the project, for example `label: "Demo planner: keyword/template matching (not a language model)"`.
  - **`app/ai/pipeline.py`**: `ProjectPipeline` has six named stages. `plan` is implemented. It runs in **one transaction**: the project, its tasks and 2 audit entries are committed together, or everything rolls back. Tasks are created **unassigned** (`assignee = null`, status `todo`), and the project moves to stage `allocate`.
  - **Projects API**, scoped to the organization:
    - `POST /api/projects` (**managers only**). The body is `goal_text` (10–2000 characters), an optional `title` and an optional `deadline`. Extra fields such as `org_id` or `status` are **rejected** (422).
    - `GET /api/projects` and `GET /api/projects/{id}`, for any role in the org. They return the tasks, assignee names, provenance and plan summary.
    - Planning errors return 422 with a clear message, and nothing is saved.
    - Another organization's projects return 404.
- **Allocation engine (Day 2 M3)**: full explanation with a worked example in **[docs/ALLOCATION.md](docs/ALLOCATION.md)**.
  - **`app/modules/allocation/engine.py`**: pure functions with no database, no AI and no randomness.
    - `score = 0.55 × skill_match + 0.25 × capacity_after + 0.20 × availability`. It's always between 0 and 1, rounded to 3 decimals.
    - `skill_match` = average over the required skills of (level ÷ 5). AI agents count as level 4 in their listed capabilities.
    - `capacity_after` = max(0, 1 − (open hours + task hours) ÷ weekly capacity). AI agents use a nominal 40 h.
    - `availability` = the employee's availability (active agents count as 1.0).
    - **Hard exclusions**, counted per reason: unavailable, no matching skills, agent inactive, agent lacks a required capability.
    - **Ranking:**
      - candidates who would exceed 100% capacity are ranked after everyone with room (with a warning)
      - then by score
      - ties broken by skill match, then capacity, then **people before agents**, then name, then id
    - **Balancing:** tasks are processed high → medium → low priority, and each recommendation tentatively adds hours, so work spreads out.
    - **Fairness:** the engine's input type contains only skills, availability, capacity and open work. Evaluations and personal data are never inputs.
  - **`app/modules/allocation/service.py`**:
    - Loads candidates **only from the caller's organization**, saves the **top 3** proposals per task (`status = proposed`), moves the project to `request_approval` and writes a `project.allocated` audit entry (method, weights, eligible and excluded counts per task).
    - Runs in **one transaction**.
    - **Never assigns tasks.**
    - Re-running replaces the still-`proposed` proposals with no duplicates. It's allowed until the assignments are approved (409 afterwards). Since M4, re-running while an approval is pending supersedes that approval request.
  - **Explanations** are built from the score breakdown by a **fixed template (no AI)**. Example: *"Recommended: Tomás García, score 0.83. Skills: Security 5/5, Python 3/5. Workload after this task: 25% of 40 h. Availability: 100%."*
  - **API:**
    - `POST /api/projects` runs plan + allocate (and, since M4, request_approval).
    - `GET /api/projects/{id}/proposals` (any role in the org) returns ranked proposals with breakdowns, explanations and exclusion reasons.
    - `POST /api/projects/{id}/allocate` (managers only) re-runs allocation.
  - **Seeded demo results** for the portal goal:
    - Mei (requirements), Priya (API design), **Diego (backend; Priya would be at 120%)**, Tomás (authentication), Kwame (UI), Marcus (frontend), Hana (analytics), Ben (test plan, tied with the QA Planner Agent), **DocsWriter Agent (documentation)**
    - Olivia (on leave) is never proposed
- **Manager approval (Day 2 M4)** in `app/modules/approvals/service.py`:
  - **Pause:** the pipeline's `request_approval` stage opens one `pending` approval request (it records exactly which proposals it covers) and sets the project to `awaiting_approval`. **Tasks stay unassigned.**
  - **Approve** (`POST /api/projects/{id}/approve`, managers only): the body carries the `approval_id` the manager reviewed and optional overrides (`task_id`, candidate, **required reason**). Each task goes to the recommended candidate or the override. Proposals become `approved`, `overridden` or `rejected`, and the project moves to `execute`.
  - **Reject** (`POST /api/projects/{id}/reject`, managers only, reason required): nothing is assigned, the proposals are marked rejected and the project returns to `allocate`, where recommendations can be re-run.
  - **Safe against duplicate submissions:** the request is claimed with one atomic conditional update (`UPDATE … WHERE status = 'pending'`). Only one caller can change it; any repeat or concurrent submission gets 409 and changes nothing. SQLite also runs writers one at a time.
  - **Stale views can't be approved:** re-running recommendations marks the old request `superseded`, so approving the old `approval_id` returns 409. An `approval_id` from another project returns 422.
  - **One transaction:** the claim, every assignment, proposal statuses, the stage change and the audit entries commit together. Any error (for example an invalid override) rolls back everything, including the claim, so the request is still pending.
  - **Overrides are checked:** the candidate must be an employee or an **active** AI agent of the **same organization**; one override per task; the task must be an unassigned task of this project. A task with no eligible candidate must get a manual choice before approval is possible.
  - **Audit:** `approval.requested`, `task.assigned` (one per task, with source `recommended` or `override`, the reason and what was recommended), `approval.approved`, `approval.rejected`.
  - `GET /api/projects/{id}/proposals` now also returns the approval (status, who decided, when, reject reason). The dashboard's pending approvals include the project title.
- **Projects UI (Day 2 M4)**:
  - **Projects list** (`/projects`): stage badge, task counts, "New project" for managers.
  - **New project** (`/projects/new`): goal text, optional title and deadline, an example button, and a note that Demo AI mode uses keyword/template matching, not a language model.
  - **Project page** (`/projects/{id}`):
    - the goal, the plan's provenance label and the scoring formula
    - each task with its top 3 candidates: score bar, explanation, the three score parts, "Over capacity" and "AI agent" badges, and how many candidates were excluded and why
    - for managers while approval is pending: an "Assign to" picker per task (recommended, alternatives, any other employee or active agent), a required reason when overriding, **Approve**, **Reject all** (with reason) and **Re-run recommendations**
    - employees see the same information without any controls
    - after the decision: who approved and when, and each proposal marked Approved, Overridden by manager or Not chosen
  - The dashboard's pending approvals link to the project.
- **AI agent execution (Day 2 M5)**: plain-language explanation in **[docs/AGENT_SAFETY.md](docs/AGENT_SAFETY.md)**.
  - **Tool registry** (`app/ai/tools/registry.py`): the only way an agent can act. Every call is checked in this order:
    1. the tool exists (unknown names are denied)
    2. it is on the agent's `allowed_tools` list (otherwise denied)
    3. the agent, task and run belong to the caller's organization (otherwise denied)
    4. sensitive tools are **never executed**: they create a pending approval request
    - Every call (ok, denied, waiting for approval, refused) is appended to `AgentRun.tool_calls` and written to the audit log.
  - **Tools** (`app/ai/tools/builtin.py`), each limited to the run's own task:
    - `read_task_context`, `search_memory` (simple keyword search for now)
    - `save_task_artifact`: text only (spec, test plan or doc, 20–20,000 characters); never executed
    - `update_task_status`: only `in_progress` or `review`; marking a task done needs a human
    - `request_deployment`: sensitive, never executed
    - There is no tool for running code, shell commands or SQL.
  - **Agent runner** (`app/ai/agent_runner.py`): one recorded run per task.
    - A run can start only for a task assigned to an **active** agent of the caller's organization, in a project whose assignments were **approved**.
    - Starting is an atomic claim (`UPDATE … WHERE status = 'todo'`), so a task can't be run twice.
    - Steps: read context → search memory → the AI proposes a document → save it → any tool calls the AI asked for (checked like all others) → move the task to **review**.
    - A run ends as `succeeded`, `blocked` (a sensitive request is waiting) or `failed`.
    - **On failure everything is rolled back** (document, status change, approval requests). The run is kept as failed with the reason, and the task returns to `todo`.
  - **Work products** (`app/ai/agent_work.py`): in Demo AI mode, documents come from **fixed templates** (test plan, technical specification, release checklist, working document) filled with the task and project details. The second line of every document says it is not written by a language model, and the run carries the label "Demo AI mode: fixed template (not a language model)". The label is derived from the provider actually used.
  - **Sensitive-tool decisions** (`POST /api/approvals/{id}/decide`, managers only): approve or reject (a rejection needs a reason). The request can be decided only once (409 afterwards). The decision is added to the run's steps and audited. **No real deployment exists in this MVP; approving only records the decision.**
  - **API:**
    - `POST /api/tasks/{id}/run-agent` (managers only) runs one agent task and returns the recorded run.
    - `POST /api/projects/{id}/execute` (managers only) runs every ready agent task (the pipeline's `execute` stage).
    - `GET /api/projects/{id}` now returns each task's saved documents and agent runs (steps, label, sensitive requests).
    - The dashboard's pending approvals include agents' sensitive requests ("Release Assistant Agent requests request_deployment: …").
  - **UI** (project page):
    - an "AI agent work" panel with "Run all ready AI agent tasks"
    - per task: status badge, "Run AI agent" button (managers), the run result with its label, the step list, and the saved document shown as plain text
    - a sensitive request shows "It was not executed" with Approve / Reject for managers; employees see "Only managers can decide"
    - once a task is assigned, the candidate comparison folds into "Why this assignment?"
  - **Seeded demo result:** for a goal mentioning deployment, the QA Planner Agent writes a test plan, the DocsWriter Agent a working document and the Release Assistant Agent a release checklist plus a deployment request that waits for approval.
- **Task workflow and review (Day 2 M6)**: plain-language explanation in **[docs/TASK_WORKFLOW.md](docs/TASK_WORKFLOW.md)**.
  - **Workflow** (`app/modules/tasks/workflow.py`): `todo → in_progress → review → done`, with rework going back.
    - Work is possible only in a project whose assignments were approved (stage `execute`).
    - **Start / submit:** for a person's task, by the assignee or by a manager on their behalf. The audit log records `on_behalf_of_employee_id`, and a note written by a manager starts with "Recorded by … on behalf of …". AI-agent tasks move only through agent runs.
    - **Submit** takes an optional note, saved as a "Completion note" document on the task.
    - **Review** (managers only, **never their own work**): rating 1–5, optional comment, outcome `accepted` or `rework`. A rework needs a comment.
      - accepted → the task is `done` and `completed_at` is set
      - rework → a person's task returns to `in_progress`, an agent's task to `todo`; `rework_count` goes up by one
    - Every step is an atomic conditional update on the task's current status, so a duplicate or stale request gets 409 and changes nothing. Each step is one transaction.
    - **Project completion:** when the last task is accepted, the project becomes `completed` (stage `done`) and `project.completed` is audited.
  - **Agent rework:** the reviewer's comments are returned by `read_task_context`, and the next run's document lists them under "Reviewer feedback to address". (In Demo AI mode the template only lists the feedback; it doesn't rewrite the content.)
  - **Review privacy:** rating and comment are visible to managers and to the person whose work was reviewed. Other employees see only the outcome. Reviews of AI agents are visible to everyone in the organization.
  - **API:**
    - `POST /api/tasks/{id}/start`, `POST /api/tasks/{id}/submit` (assignee or manager)
    - `POST /api/tasks/{id}/review` (managers only)
    - `GET /api/tasks?mine=true|false`: the task board list (every task of the organization, or only the caller's)
    - `GET /api/projects/{id}` now also returns each task's reviews, `rework_count` and `completed_at`.
  - **UI:**
    - **Tasks page** (`/tasks`): a board with four columns (To do, In progress, In review, Done), an "All tasks / My tasks" switch (employees start on "My tasks"), and the workflow buttons on each card.
    - **Project page:** "Start work", "Submit for review" with a note, the review form (rating, comment, Accept / Send back), the review history, a "Sent back n×" badge and "Run AI agent again" after a rework.
    - Reviews show a note that they are evidence for evaluations, not employment decisions.
- **Evidence-based evaluations (Day 3 M7)**: plain-language explanation in **[docs/EVALUATIONS.md](docs/EVALUATIONS.md)**.
  - **Engine** (`app/modules/evaluations/engine.py`): pure functions with no database, no AI and no randomness. It takes one task's evidence and returns a score per dimension with the evidence it is based on.
    - quality = accepted rating ÷ 5
    - timeliness = 100% if on time, minus 20% per day late (needs a due date)
    - rework = 0 → 100%, 1 → 70%, 2 → 40%, 3+ → 20%
    - reliability (AI agents only) = share of the agent's runs on the task that didn't fail
    - weights: people 50/25/25, agents 40/20/20/20; the overall is a weighted average of the dimensions **with evidence**
    - a dimension without evidence is `insufficient_evidence`; with fewer than 2 scored dimensions there is **no overall score**
    - never used: output length, speed, hours logged, personal attributes (the input type has no such fields; estimated hours and priority are context only and tested not to change the result)
  - **Created automatically** when a manager accepts a task, in the same transaction (if it fails, the acceptance is rolled back too). One evaluation per task. `POST /api/tasks/{id}/evaluate` (managers) fills in a done task without one, for example tasks accepted before this feature or seeded as done. The pipeline's `evaluate` stage does the same for a whole project.
  - **Stored inputs:** the evidence used is saved with the evaluation, so it can be reproduced.
  - **Manager review** (`POST /api/evaluations/{id}/review`, managers only): accept, adjust (new overall score 0–1 **and** a reason) or dismiss (a reason). Adjusting is refused when there is no overall score. Never on one's own work. Decided once (409 afterwards). The system's score is kept beside an adjustment.
  - **Privacy:** an evaluation of a person is visible to managers and that person only; others see on the project page that one exists and is private. Evaluations of AI agents are visible to everyone in the organization. `GET /api/evaluations` returns only what the caller may see. The employee profile shows them under the same rule (unchanged from Day 1).
  - **Audit:** `evaluation.generated`, `evaluation.accepted`, `evaluation.adjusted`, `evaluation.dismissed`.
  - **UI:**
    - **Evaluations page** (`/evaluations`, new in the navigation): an "All / Pending review" switch, a notice that these are recommendations and not employment decisions, and per evaluation the overall score (or "Insufficient evidence: no overall score"), a table of dimensions with score, weight and evidence, the task's context, the method label and disclaimer, and Accept / Adjust score / Dismiss for managers.
    - **Project page:** each done task shows its evaluation summary with a link, "visible only to managers and the assignee", or "Generate evaluation" for managers.
- **Organizational memory (Day 3 M8)**: plain-language explanation in **[docs/MEMORY.md](docs/MEMORY.md)**, migration and recovery in **[docs/MIGRATIONS.md](docs/MIGRATIONS.md)**.
  - **Migration `9bad84e2455e`** (additive): `memory_items.project_id` (FK, indexed), `memory_items.archived` (default false), and the unique index `uq_memory_items_org_source` on (`org_id`, `source_type`, `source_id`). It stops with a clear message, changing nothing, if duplicates already exist. Downgrade keeps all rows. Applied to the temporary test databases and the **browser-test copy only** (backup `workforceos.browser-test.before-m8.db`). **The original is not migrated.**
  - **Lessons only from accepted work:** created when a manager accepts a task, in the same transaction (a failure rolls back the acceptance). Each stores the organization, source task, project and creation date. A manager can fill in lessons for work accepted earlier (`POST /api/tasks/{id}/lesson`), and the pipeline's `remember` stage does the same for a whole project.
  - **One lesson per task, also under concurrency:** the service returns an existing lesson, and the database's unique index is the final guard. `ensure_lesson` catches the duplicate insert (IntegrityError), rolls back and returns the saved lesson. Tested with two threads that both pass the "exists?" check at the same moment: exactly one row and one audit entry.
  - **Content** (`app/modules/memory/lessons.py`, fixed template, labelled as Demo AI mode):
    - includes the project title and goal, task title, skills, delivered documents with section headings, feedback on an **AI agent's** work, and an optional **"Lesson learned"** the manager writes when accepting (a new optional `lesson` field on the review; refused with a send-back)
    - never includes ratings, evaluations, review comments on a person's work, people's names, or completion-note text
  - **Redaction** (`app/modules/memory/redaction.py`): API keys (`sk-…`, `ghp_…`, `github_pat_…`, `AKIA…`), values after password/token/secret/api key, emails and phone numbers (9+ digits; dates are kept) become `[redacted]` before storage. The number of redactions is audited.
  - **Search** (`app/modules/memory/search.py`): a `MemorySearch` interface with a portable `KeywordMemorySearch`.
    - scoring: 3 points per query word in the title, 2 in the source task's skills, 1 in the content, +2 if every word matches; stop words dropped, plurals matched
    - only hits with a score above 0, best first then newest; each hit lists its matched words
    - plain messages when nothing matches or the query has no searchable words
    - filters: project, skill, kind, date range, archived (managers only)
    - **organization isolation is in the SQL query itself**
  - **Agents learn:** `search_memory` uses the same search, scoped to the run's organization, excludes archived lessons, and returns the top 3 with their source and takeaways. The runner searches with the task's title and skills, and the agent's document lists the lessons under "Lessons from organizational memory".
  - **Archive / restore** (managers, with a reason; decided once): hidden from search and agents but kept; audited.
  - **API:** `GET /api/memory`, `POST /api/tasks/{id}/lesson`, `POST /api/memory/{id}/archive`, `POST /api/memory/{id}/restore`. The project detail returns each task's `lesson_id`.
  - **UI:**
    - **Memory page** (`/memory`): search box, project / skill / date filters, "Show archived" for managers, result cards (title, source task and project links, date, skills, takeaways, matched words and relevance, full lesson), archive/restore with a reason, and `?lesson=<id>` highlighting.
    - **Review form:** an optional "Lesson learned" box with a warning that it is shared organization-wide.
    - **Project page:** "lesson saved from this work" link, or "Save lesson to memory" for managers.
- **Audit log (Day 3 M9)**:
  - **`GET /api/audit`** (**managers only**; employees 403, anonymous 401). Entries can contain ratings and evaluation scores. It is **read-only**: there is no endpoint to change or delete entries (405).
  - Filters: area (projects, approvals, tasks, agents, evaluations, memory, system), who acted (person, AI agent, system), project, entity, date range, and text search over the description. Paged (25 per page in the UI, at most 200 per request), newest first. Invalid filter values get 422.
  - **Organization isolation in the query itself.** Names used in descriptions are also looked up within the organization only.
  - **Plain-language descriptions** for all 28 action types (unknown ones fall back to a readable form), for example *"Elena Petrova approved 9 assignments for 'Partner API Launch', 2 overridden"*, *"Elena Petrova sent back 'Write test plan and test cases' (rating 2/5)"*. Each has the actor's name and a link to the project, task or lesson; the raw details can be expanded.
  - The text search runs over the built descriptions in Python after the database filters. That's fine at demo scale, but a large organization would need a database-side search.
  - **Dashboard feed:**
    - every entry is a plain sentence with a link
    - individual agent tool calls are left out (too detailed; they're in the audit log)
    - **employees never see `evaluation.*`, `task.reviewed` or lesson archive/restore activity** (rules in `app/modules/audit/visibility.py`)
  - **UI:** an **Audit log** page (in the navigation for managers only; employees who open it get "managers only") with search, area / actor / project / date filters, a table (when, area, who, what happened, expandable details) and Newer/Older paging. The dashboard's "Recent activity" shows the descriptions and has a "Full audit log" link for managers.
- **Security review (Day 3 M10)**: full report in **[docs/SECURITY_REVIEW.md](docs/SECURITY_REVIEW.md)**.
  - **Dependency scans** (authorized by the owner; package names and versions only were sent): `npm audit` found 0 vulnerabilities in 432 packages, and `pip-audit` found none in 34 backend packages.
  - **Automated sweeps** driven by the API's own route list (new routes fail the tests until covered):
    - **all 18 routes that take an id answer 404 to another organization, with every table unchanged**
    - list endpoints leak nothing to another organization
    - every protected route answers 401 to anonymous and unknown users
    - every managers-only action answers 403 to employees
  - **Fixed:**
    - search and filter parameters now have limits and allowed values
    - CORS is narrowed to GET/POST, the two headers used, and no credentials
    - security headers on the API (`nosniff`, `DENY`, `no-referrer`, `no-store`) and the frontend (`nosniff`, `DENY`, referrer policy, permissions policy)
    - a JSON 500 handler with a generic message (details logged on the server only)
    - the frontend only follows internal links
  - **Known limits** (documented): demo login isn't authentication; no Content-Security-Policy yet; no rate limiting; public `/docs`; pattern-based redaction; SQLite; the original database isn't migrated.
- **README and fresh-clone test (Day 3 M11)**:
  - **[README.md](README.md)** rewritten: features, architecture, Windows setup in PowerShell (Git, Node ≥ 20.9 and uv via `winget`; uv downloads Python 3.12 itself), demo users, a 7-step tour, Demo AI mode, tests, demo reset, security limits, troubleshooting and a documentation index. A prominent warning says to back up an existing `workforceos.db` and follow docs/MIGRATIONS.md instead of running `alembic upgrade head` on it.
  - **[docs/AI_PROVIDERS.md](docs/AI_PROVIDERS.md)**: how the provider layer works, how to read `/api/ai/status`, every setting in `backend/.env`, safe key handling, and what enabling a real provider would take. **Nothing was activated**: `LIVE_PROVIDERS_ENABLED` stays `False` and the provider classes still refuse to run.
  - **Link check:** a read-only script checked all 57 relative links and `#anchors` in README.md, PROGRESS.md and docs/*.md: **0 broken**. A planted broken file link and anchor were both caught, so the checker works.
  - **Fresh-clone test** (in a temporary folder, cloned from the local repository at `173fa1a` because nothing is pushed; the main project folder was never modified or migrated):
    - `uv sync` → Python 3.12.16; `alembic upgrade head` created a **new** database inside the clone (all 3 migrations); `app.seed` added both organizations; `npm ci` installed 358 packages.
    - In the clone: **206 tests passed**, lint and production build passed.
    - With the README's default ports (the preview servers were stopped for the test and restarted afterwards on the browser-test copy), the full tour worked in the browser: plan → approve (including an override to Aisha with a required reason) → three AI agents ran → Aisha started and submitted → manager accepted with a lesson → evaluation (pending review) → lesson found by search → every step in the audit log. All 8 pages loaded with **no console errors** in a fresh tab.
    - The clone was then deleted (path-checked first); nothing else was removed.
  - **Found and fixed in the README during the test (M11):** on a fresh database, Aisha is not recommended for any task of the first project, so the tour now says to override one task to Aisha if needed. Button names, the planner's keywords and the source of explanations (deterministic code, not AI) were corrected to match the app.
- **Demo script (Day 3 M12)**: **[docs/DEMO_SCRIPT.md](docs/DEMO_SCRIPT.md)**.
  - Goal: *"Launch a partner API with docs and a test plan, and deploy it to production"* with a deadline about 10 days ahead. It was chosen from four candidates compared on fresh seeds: 6 tasks (easy to read on stage), two AI agents, and a deploy task that shows a **sensitive tool waiting for approval**.
  - Each step has **Do / Say / See**, a timing (total 7:00), and the exact expected recommendations and scores.
  - **Verified by a dry run** of the whole path on throwaway databases (a scratch script that refuses to run unless the database is in a new temporary folder; network blocked). Results:
    - Aisha is never the top recommendation on a fresh seed (always alternative #2), so the script **overrides "Implement backend services" to Aisha with a reason**, which also shows the override rule.
    - DocsWriter Agent: document saved, task in review. Release Assistant Agent: run **blocked** at `request_deployment`, approval pending; approving records *"nothing was executed"*.
    - Aisha starts and submits; the manager accepts with rating 4 and a lesson → evaluation **90%** (quality 80%, timeliness 100% with the due-date evidence, rework 100%), pending review; `load test` finds the lesson; the audit log shows every step; employees get 403 on the audit log.
    - Every API call took under 200 ms.
  - **Reset instructions** for a fresh clone and for the owner's machine (browser-test copy only, via `$env:DATABASE_URL` in one window), always with a backup and the dry run first. Checked that the variable resolves to the browser-test copy, and that **without it the tool targets the original database**, so the script says to stop if the `Database:` line names `workforceos.db` on the owner's machine.
  - **Fallback table** (refresh, restart the backend, out-of-order data, missing task, empty dashboard) and a backup recording to be made during the M13 rehearsal.
  - The README links to the script and lists it in the documentation index.
- **Full rehearsal (Day 3 M13)**: **[docs/REHEARSAL.md](docs/REHEARSAL.md)**, screenshots in [docs/rehearsal/](docs/rehearsal/).
  - **Safeguards:** backup `workforceos.browser-test.before-rehearsal.db` (SHA-256 identical to the copy, integrity ok, still identical at the end, **kept**); previews stopped before each of 3 resets; every reset ran the dry run, parsed its `Database:` line and aborted unless it named the browser-test copy; the original `workforceos.db` hash and timestamp were unchanged throughout.
  - **Script steps 0–9 all passed** with real clicks and typing: all 17 recommendation candidates matched the script; override needs a reason; two agents ran (DocsWriter finished; Release Assistant's `request_deployment` blocked until approved, *nothing was executed*); Aisha started and submitted; review; evaluation 90% with due-date evidence; lesson found by `load test`; every step in the audit log.
  - **Extra checks passed:** employee can't see the audit log, review controls or others' evaluations; rework (comment required) and agent re-run; reject a sensitive request (reason required); agent evaluations with the Reliability dimension; adjust (shows the calculated and adjusted score) and dismiss (reason required); agents page run history; lesson privacy (no name, no review comment); employee feed without private activity; clean consoles. **Cross-organization isolation was checked by script** (no Orbit user in the UI): 404s and empty lists.
  - **Six script problems fixed** (collapsed *Steps*/*Document* sections, audit order, date entry by digits, dashboard link lands at the top, the switcher remembers the last user, seeded card in *In review*). Steps 1–5 were **repeated** after reset #2 with the corrected script and passed (recommendations matched again on a different day).
  - **No application bugs found; no code changed.** Tests 206 passed, lint, TypeScript (`tsc --noEmit`) and build passed.
  - The browser-test copy was reset once more at the end, so it is ready for the presenter.
- **Browser-test database isolation:**
  - The preview backend (`.claude/launch.json`) runs with `uvicorn --env-file backend/browser-test.env`, which points it at `backend/workforceos.browser-test.db`. It began as a copy of the real database; it is now migrated to `9bad84e2455e` and holds fresh demo data (M13 reset). Never refresh it by copying the original (see "Browser testing" below).
  - Both files are git-ignored and never committed.
  - The copy carries a visible marker: Nova is named "Nova Software Inc. (browser-test copy)". This proved the server reads the copy while the original's hash stayed unchanged.
- **Tests**: 206 backend tests passing, all on temporary databases.
  - `test_security.py` (21):
    - the route-coverage guard
    - the isolation sweep over 18 id routes, with a full database snapshot
    - the leak check on list endpoints
    - client-supplied org ids ignored
    - 401 on every protected route for 3 kinds of bad user
    - 403 on every managers-only action for employees, with nothing changed
    - employees can read what they should
    - public routes reveal no secrets
    - a forced crash shows no internals
    - clear 404/405/422s with nothing saved
    - 8 input-limit cases
    - injection-style search input treated as text
    - security headers
    - CORS limited to the frontend
  - Live check on the copy: the dashboard loads, a cross-origin POST from the frontend passes CORS, and the frontend headers are present.
  - `test_audit.py` (9):
    - only managers can read; read-only (405 for writes)
    - organizations only see their own entries
    - readable descriptions with names and links, newest first
    - filters by area, actor, project and entity, with invalid values refused
    - text search and dates
    - paging limits
    - **employees never see private activity on the dashboard** (evaluations, reviews, archive reasons)
    - the private-action rules themselves
  - Browser check on the copy: 101 entries for Nova, paging (page 2 of 5), area filter, search, "no matches", clear; Employee view (no navigation entry, "managers only" page, private activity missing from the feed).
  - `test_memory.py` (23):
    - a lesson contains only shareable facts (no names, notes or private review comments); agent feedback is included
    - **redaction** of keys, passwords, emails and phones (dates kept)
    - accepting work creates one lesson with organization, task, project and date; **unaccepted work never does**; lesson text is refused with a send-back
    - backfill is never duplicated, and is limited to managers and the own organization
    - **the database rejects a second lesson for a task**; **two concurrent requests create exactly one**
    - a failure while saving the lesson rolls back the acceptance
    - **relevance:** the best lesson ranks first, title beats content, matched words reported, deterministic
    - filters by project, skill, kind and date
    - **missing results** reported plainly (no match, only stop words, empty organization)
    - **organizations never see each other's lessons** (API, search, archive, backfill)
    - employees read, managers change; archived lessons hidden from search, agents and employees, and can be restored
    - **an agent uses a lesson from earlier accepted work**; agent memory search is scoped to its organization
    - the project page links tasks to lessons; the `remember` stage fills in missing lessons
    - **migration:** upgrade, data kept, downgrade, data kept, upgrade again; refusal over duplicate rows, changing nothing
  - Browser check on the migrated copy:
    - accept the reworked test plan with a lesson (its email redacted)
    - "Save lesson to memory" for earlier work
    - Memory page: highlight from a link, search ranking, skill filter, no-results message, archive with a required reason, "Show archived"
    - **the QA agent's test plan on the next project includes the earlier lesson**
    - Employee view (no archived lessons, 403 on archive)
    - Orbit isolation (0 results, 404s)
    - The pane was hidden for part of the check, so some buttons were triggered with JavaScript `click()`, which runs the same React handlers. A full-width screenshot of the Memory page was taken.
  - `test_evaluations.py` (12):
    - scores follow the documented rules, and every score cites its evidence
    - lateness and rework lower the score
    - **missing evidence is reported, not invented**; too little evidence gives no overall score
    - agents get a reliability dimension from their runs
    - deterministic, always between 0 and 1, **no forbidden inputs**, context fields don't change the result
    - accepting a task creates a pending evaluation with its inputs stored and audited
    - rework and agent runs are reflected
    - a done task without a review gets "insufficient evidence", is never duplicated, and can't be given an invented score
    - **a failed evaluation rolls back the acceptance**
    - **evaluations are private** to managers and the person evaluated (list, project page, profile)
    - accept / adjust / dismiss with reasons; duplicates get 409; invalid decisions get 422
    - only managers decide, never about their own work; other organizations get 404
  - Browser check on the database copy: evaluations created for earlier accepted tasks, a new one created on accepting the agent's documentation, accept and adjust from the Evaluations page, Employee view (own and agent evaluations only, no buttons, Mei's marked private).
  - `test_task_workflow.py` (17):
    - the assignee starts and submits their own task (the note is saved; audited)
    - an employee can't update someone else's task (403)
    - a manager can act on behalf, and that is recorded
    - steps must follow the workflow (409 otherwise), including agent tasks and unapproved projects
    - accepting marks the task done
    - rework needs a comment and returns the task to the assignee
    - only managers review, and **never their own work**
    - **duplicate reviews get 409 and change nothing**; a stale concurrent review loses the atomic claim
    - invalid reviews change nothing; **a failure during review rolls back**
    - **review details are private** to managers and the person reviewed
    - an agent's rework goes back to `todo` and the next run gets the feedback
    - another organization gets 404
    - the project completes when every task is accepted
    - a seeded task in review can be accepted
    - the task board lists tasks and filters "my tasks"
  - Browser check on the database copy: send an agent's work back and re-run it, start/submit/accept on behalf, review privacy as Employee, Aisha's own start and submit from the board, review from the board.
  - `test_agent_execution.py` (19):
    - a run saves a labelled document and moves the task to review (not done)
    - the QA agent produces a test plan
    - **a sensitive tool is not executed** and waits for a human; it shows on the manager's dashboard only
    - approving is recorded once (duplicates get 409); rejecting needs a reason
    - employee 403, missing user 401, other organization 404
    - runs refused for human tasks, paused agents and projects not yet approved
    - a task can't be run twice; a stale second start loses the atomic claim
    - **tools requested by a (fake) model are permission-checked**: a deployment the agent isn't allowed, an unknown tool and "mark done" are all refused and logged
    - invalid model output falls back to the demo template, with the reason recorded
    - **a failed run is recorded, rolled back and can be retried**
    - "run all" runs each ready agent task once and leaves human tasks alone
    - agent actions are audited
    - registry: tools outside the allow list and unknown tools denied, organization mismatch denied, tools only touch the run's own task, arguments validated, memory search stays inside the organization
  - Browser check on the database copy: run one agent, run all, employee view without buttons, approve the deployment request, agent statistics.
  - A guard in `conftest.py` now applies to **every** test and fails any connection to a non-local address.
  - `test_approval.py` (17):
    - a new project waits for approval with all tasks unassigned
    - approve all assigns the recommended candidates and updates workload
    - overrides to an alternative and to someone outside the top 3
    - employee 403, missing user 401, other organization 404, with nothing changed
    - override to another organization's member or a paused agent is refused and **rolled back**
    - **duplicate submissions return 409 and change nothing** (exactly one approval and 9 assignments in the audit log)
    - a stale concurrent request loses the atomic claim
    - re-running supersedes the pending approval, and the old one can't be approved
    - an approval id from another project is refused
    - no decisions after execution started
    - reject assigns nothing and allows new recommendations
    - **failure midway rolls back the whole approval**
    - invalid bodies change nothing
    - a task without candidates needs a manual choice
    - the full audit trail
  - Browser check on the database copy (page text and structure; the browser pane was hidden, so no screenshots): employee view without controls, re-run, reject with reason, create via the form, override with a required reason, approve, list and dashboard updates.
  - `test_allocation.py` (23):
    - the documented formula and example (Tomás = 0.828)
    - normalization across a grid of inputs
    - missing skills
    - all 4 exclusion rules
    - no eligible candidate
    - over-capacity ranking
    - tie-breaks
    - balancing
    - priority order
    - top-3 limit
    - order-independence
    - no evaluation or personal fields
    - proposals created and **never assigned**
    - expected seeded recommendations
    - the documented Priya 105% example
    - org isolation (no Orbit candidates; 404s)
    - roles (403/401)
    - re-runs with no duplicates
    - 409 after approval is requested
    - **rollback on failure**
    - **past evaluations don't change results**
    - audit details
    - workload unchanged
  - `test_planner.py` (25):
    - template selection and order
    - generic plans
    - whole-word matching
    - plural/case handling
    - determinism
    - skipped templates and a clear error when nothing fits
    - title derivation
    - plan schema limits
    - rejection of unknown skills
    - provenance not taken from model output
    - manager creates with **unassigned** tasks
    - employee gets 403 and a missing user gets 401, with nothing saved
    - invalid or extra fields rejected with nothing saved
    - Orbit gets a clear 422
    - cross-org 404s
    - a rejected AI plan saves nothing
    - **simulated failure mid-save rolls back the project, tasks and audit entries**
    - audit entries
    - dashboard update
  - `test_ai_providers.py` (14):
    - default Demo
    - Demo fallback for a missing key, incomplete config or unknown provider
    - real providers not enabled even with a key, and refusing to run
    - keys never leaking
    - deterministic, validated Demo output
    - invalid output raising an error
    - one retry, then Demo fallback with a reason
    - honest status endpoints
  - `test_seed_reset.py` (12): path resolution, migrations matching the models, the slug backfill, seed idempotency, reset dry run, demo-only reset with a third org preserved, refusing non-SQLite databases.
  - `test_read_api.py` (14): rejection of a missing or unknown user, manager access, employee access, evaluation visibility, org-scoped lists, cross-org 404s, ignored client org IDs, dashboard and profile figures.
  - The frontend was checked manually in the browser: every page, the department filter, the role switch and evaluation privacy.

## Decisions changed from the plan
- **shadcn/ui was replaced by small hand-written Tailwind components** (`frontend/src/components/ui.tsx`). Four pages didn't justify about five extra libraries and an interactive setup step. These components can be swapped for shadcn later if needed.
- **Memory search uses a keyword ranker, not SQLite FTS5.** The plan named FTS5 with a LIKE fallback. M8 built `KeywordMemorySearch` behind the planned `MemorySearch` interface instead: portable to PostgreSQL, deterministic and explainable, and fast enough for demo-sized data. A full-text implementation can replace it later ([docs/MEMORY.md](docs/MEMORY.md)).

## Known issues / bugs
- Notes from AgentAxis R2 (2026-12-14):
  - Page animations use the browser's view transitions. Browsers without them simply switch pages without the
    animation; everything else works the same.
  - The light/dark choice is kept per device (in the browser), not per account.
- Notes from AgentAxis R1 (2026-12-13):
  - **Fixed during R1:** picking the 2nd or 3rd suggestion was first recorded as "recommended"; now only the top
    suggestion counts as recommended, anything else is an override. Availability is a number from 0 to 1, so the
    "not available" check now refuses 0 instead of comparing with a word.
  - **Fixed:** a SQLAlchemy deprecation warning (`.tuples()`) in the workspace code.
  - The Next.js production build bakes the backend address (`API_URL`) into its routes. A build made for a test port
    keeps calling that port, so rebuild with the default after testing on another port (done after the R1 checks).
  - The owner's running backend (started without `--reload`) keeps running the pre-R1 code until it is restarted.
    `agentaxis.db` is already upgraded, so until that restart the old code answers with errors.
  - The backend still doesn't check the database's migration revision at startup.
- Notes from AgentAxis P4 (2026-12-13):
  - **Fixed:** after logging in from `/login?next=/tasks` the app went to Home, because the page gate redirected a
    signed-in user away from /login before the form could. The gate now does that redirect itself and honours `next`.
  - **Changed:** deleting a role now needs a paid plan (it couldn't be recreated on Free). Renaming stays free.
  - Next.js "instant navigation" validation is limited to pages that opt in (`next.config.ts`): every page waits for
    the browser-side login check, so none can be instant by design.
  - This Next.js keeps pages you leave mounted but hidden (React `<Activity>`), so the same form can be in the page
    twice; browser tests must target visible elements.
  - Not yet built: email verification and password reset (no email service is wired in), and a payment gateway
    (plans are switched on with licence codes).
- Notes from the first push to GitHub (2026-11-18, approved by the owner):
  - The repository `Ishraq-Ahmed007/WorkForceOS_AIBC2026` was empty. All 18 commits up to `568f787` were pushed to `main`; local `main` now tracks `origin/main`, and GitHub's `main` matched the local commit exactly.
  - **Before pushing, every version of every file in the history was scanned for secrets.** The only hits are intentional fakes in the tests (a fake `sk-test-…` key and the redaction-test strings) and a `SecretStr` type declaration. No `.env`, `browser-test.env` or database file was ever committed, and all commits use the GitHub no-reply email.
  - Not checked: whether the repository is public or private (the GitHub CLI isn't installed), and a fresh clone from GitHub.
- Notes from the release-readiness review (2026-11-18):
  - **Fixed (docs):**
    - Start and restart commands in docs/DEMO_SCRIPT.md, the README note and this file now use `--env-file browser-test.env` on the owner's machine. The command was verified on a spare port.
    - The unsafe "copy the original over the test copy" instruction was replaced by the verified reset and create recipes (also in the local `browser-test.env` comment, which is never committed).
    - The unsafe browser-test restore in docs/MIGRATIONS.md is now flagged.
    - Smaller fixes: the dashboard approval wording, the backup recording's status, neutral wording for the demo people, the FTS5 decision recorded, docs/SECURITY_REVIEW.md limit #7, and docs/REHEARSAL.md's scope note.
  - **Found but not fixed (needs code, so a separate decision):** the backend doesn't check the database's migration revision. On an un-migrated database `/api/health` still says ok, and errors appear only on the first write.
  - **Measured on a throwaway copy of the original** (the original was opened read-only and unchanged): on an un-migrated database, dashboard, projects, tasks, evaluations and audit answer 200, while `/api/memory` and creating a project answer 500.
  - **Production frontend** (`npm run start`): every page loaded in 37–148 ms, with no console messages, in a read-only check. The saving steps weren't run in production mode. `next start` also listens on the local network address; the API stays on localhost.
  - **Left unchanged on purpose:** docs/MIGRATIONS.md's restore of a backup onto the original (Recovery, Option 2). It belongs to the owner-approved migration procedure.
- Notes from Day 3 M13:
  - The app's browser pane was hidden during the rehearsal. Clicks and typing were real, but the pane sometimes stopped drawing (the tool then refused input until it drew again), and some early screenshots are cut off on the right (capture limit at 125% display scaling). Dropdowns were operated with the keyboard.
  - Cross-organization isolation was verified with `fetch()` calls from the page, not through the UI (the switcher has no Orbit user).
  - Human timing wasn't measured, and the fallback screen recording has not been made; both are for the presenter.
  - The reset removed the manual "(browser-test copy)" label from the copy's company name; the header now says "Nova Software Inc.", as in the script.
- Notes from Day 3 M12:
  - The script's expected results come from an API-level dry run on throwaway databases. The clicks and screens will be checked in the browser during the M13 rehearsal.
  - The reset tool uses `backend/workforceos.db` unless `DATABASE_URL` says otherwise. On the owner's machine, a reset without the variable would target the original database, so the script requires reading the `Database:` line of the dry run first.
  - The fallback recording and screenshots don't exist yet; they are made during M13.
- Notes from Day 3 M11:
  - The fresh-clone test cloned the **local** repository, because nothing had been pushed to GitHub yet. The README's `git clone` URL itself was not tried. (The project was pushed on 2026-11-18; a clone from GitHub has still not been tested.)
  - `npm ci` prints a deprecation notice for eslint 9; it's a warning only (lint passes).
  - Part of the browser tour ran while the preview pane was hidden, so some fields were filled with form inputs and buttons were clicked by script instead of by mouse. The same screens were checked by reading the page and the API.
  - The preview tab's console still lists old errors from earlier hot-reloads during development (stack traces point to the main project's dev build, not the clone). A fresh tab on the clone showed none.
- Notes from Day 3 M8:
  - **The original database is behind the code.** It stays at `f0a4e7665e0b` until the owner approves migrating it (procedure in docs/MIGRATIONS.md). Until then, accepting a task while running against the original would fail.
  - A lesson from a person's task without a manager's "Lesson learned" has few takeaways, because their private review comments and notes are deliberately not copied.
  - The keyword search is fine for demo-sized data. A full-text index (FTS5 / tsvector) can replace it behind the same interface.
  - Redaction can't detect every personal detail in free text; the UI warns managers, and lessons can be archived.
  - During verification, a PowerShell helper mis-built a database path (`$f?` is read as a variable name). SQLite created an **empty 0-byte file `backend/=ro`** (no tables, no data). It was found before committing and deleted, and the helper was replaced by a read-only script. No real database was touched.
- Notes from Day 3 M7:
  - Tasks created by the planner get a due date only if the project has a deadline. Without one, timeliness is "insufficient evidence" and the overall uses quality and rework only.
  - Weights and rework steps are fixed design choices (documented), not learned from data.
  - A hydration warning appeared once during development because the page was hot-reloaded mid-edit (the old sidebar said "Evaluations" under "Coming next"); a fresh page load shows no issues.
  - The preview servers were stopped by the app during a usage-limit pause and were restarted from `.claude/launch.json` on the database copy.
- Notes from Day 2 M6:
  - Fixed: on the narrow task-board cards, the note and comment inputs were squeezed to a sliver next to their buttons. They now take a full row.
  - The demo organization has one manager (Elena). A task assigned to Elena can't be reviewed by anyone, because nobody may review their own work. Avoid assigning tasks to Elena in the demo.
  - The demo has only two logins (Elena and Aisha). Other employees' work is recorded by the manager on their behalf, which the audit log shows.
  - Console errors seen during development ("TaskActions is not defined") came from hot-reloading half-finished edits; a freshly loaded page has none.
- Notes from Day 2 M5:
  - The agent's steps are a fixed sequence chosen by our code. The AI only proposes the document and may ask for extra tool calls. A real LLM provider would plug into the same checks.
  - `search_memory` is a simple keyword search until the Day 3 memory search interface replaces it. No memory exists yet, so it returns nothing.
  - On the Agents page, "Open tasks" counts tasks that aren't done, so a task in review still counts.
  - Screenshots of the preview pane were sometimes cropped by the capture (display scale 125%). Measurements in the page and a fixed-size view showed the layout itself is fine.
  - After a PC restart, start the `backend` and `frontend` entries of `.claude/launch.json` again. The backend entry always uses the browser-test database copy.
- Fixed during Day 2 M4:
  - **Stuck form.** This Next.js version keeps visited pages hidden with their state (React `<Activity>`). Returning to "New project" showed the old text and a disabled "Planning…" button. The form now resets after a project is created.
  - **Wrong times.** The API returns UTC timestamps without a zone marker (SQLite), and the browser read them as local time. `frontend/src/lib/dates.ts` now treats them as UTC.
- Rule changed in M4: recommendations can be re-run until the assignments are approved (M3 blocked it once approval was requested).
- `plan`, `allocate` and `request_approval` each run in their own transaction. If a later stage failed after an earlier one committed, the project would stay at that stage and a manager could re-run recommendations from the project page.
- Managers may override to an employee marked unavailable (the picker labels them "unavailable"). This is left to the manager's judgment.
- Fixed during Day 2 M3: the first version recommended Priya for "Implement backend services" at **120%** of Priya's capacity, because Priya's score was 0.010 higher than Diego's (60%). Over-capacity candidates are now ranked after everyone with room.
- Windows PowerShell 5.1's `Invoke-RestMethod` garbles accented names (e.g. "TomÃ¡s") because the JSON response doesn't state a charset. The API sends correct UTF-8 (verified), and browsers read JSON as UTF-8. This is a display issue only.
- SQLite may reuse the ids of deleted rows. Re-allocation therefore checks for duplicates by (task, rank), not by id.
- `.claude/launch.json` (committed) starts the backend with its default database, `backend/agentaxis.db`. (In the demo phase it loaded `backend/browser-test.env`; that file now points at a database that was deleted and is no longer used.)
- Fixed in Day 2 M1: "Demo AI mode" misreported when `LLM_PROVIDER` named a real provider without a key.
- Found in Day 2 M1: the backend preview left from Day 1 was reading the real database. It had served only read requests (hash and row counts unchanged). It was stopped and replaced by the browser-test setup.
- Fixed on Day 1:
  - The production build failed because the sidebar and profile page read the URL outside a `<Suspense>` boundary (required by Next.js 16 for dynamic routes like `/employees/[id]`).
  - Invalid HTML: a `<div>` inside a `<p>` in `StatTile`.
- The browser console in the preview pane shows a `getComputedStyle` error from an injected anonymous script. It doesn't come from our code.
- `starlette.testclient` prints a deprecation warning that recommends `httpx2`. It's harmless; the tests suppress it at import.
- Workload counts only tasks assigned to humans that aren't done yet. Agents' open tasks are counted separately in the agent stats.
- `uv python install 3.12` reported an error creating its "minor version" shortcut on this machine. The Python 3.12.16 interpreter itself works, and `uv sync` uses it.
- Git warns about LF→CRLF line endings on Windows. This is harmless and may be normalised later with `.gitattributes`.
- There are no automated frontend tests yet. The frontend is covered by lint, type-check, build and manual browser checks.

## Next steps
1. **R3 onward** (next), in the order of [docs/AgentAxis_AI_Structure.pdf](docs/AgentAxis_AI_Structure.pdf),
   starting with clients and PromiseDesk.
2. Owner decision waiting: installing Ollama and its models (asked before it happens). (The old `workforceos*.db`
   databases were deleted on 2026-12-13 with the owner's approval.)
3. Code hardening (needs a separate go-ahead): make `/api/health` and startup report a database at the wrong
   migration revision.

## How to run (current)

### AgentAxis (from 2026-12-13)
The backend's default database is the new `backend/agentaxis.db` (no `--env-file` needed). `.claude/launch.json`
starts it the same way.
```powershell
cd backend
.venv\Scripts\python -m alembic upgrade head          # only needed after pulling new migrations
.venv\Scripts\python -m uvicorn app.main:app --port 8000   # terminal 1
```
```powershell
cd frontend
npm run dev                                           # terminal 2, then open http://localhost:3000
```
After pulling new migrations, back up `agentaxis.db` before running `alembic upgrade head`; see
[docs/MIGRATIONS.md](docs/MIGRATIONS.md).
Open the app, **create an account**, then create a workspace. To add the two sample workspaces (Nova Software with
`elena@nova-software.example` and `aisha@nova-software.example`, Orbit with `orbit@orbit-fintech.example`), run
`.venv\Scripts\python -m app.seed --sample-password <a password you choose>` in `backend`.
Licence codes for paid plans: `.venv\Scripts\python -m app.modules.plans.licences issue --plan pro --months 1`.

### Browser testing (throwaway database, never `agentaxis.db`)
Browser checks run on spare ports against a new database that is thrown away afterwards:
1. In `backend`, with `$env:DATABASE_URL = "sqlite:///<a scratch folder>/e2e.db"`: run
   `.venv\Scripts\python -m alembic upgrade head`, then `.venv\Scripts\python -m app.seed --sample-password <a password>`.
2. Start the backend on port 8100 with the same `DATABASE_URL` and `FRONTEND_ORIGIN=http://localhost:3100`.
3. In `frontend`: `$env:API_URL = "http://127.0.0.1:8100"; npm run build; npx next start -p 3100`.
4. Afterwards stop both and **run `npm run build` again without `API_URL`**: the backend address is fixed at build
   time, so a test build would otherwise keep pointing at port 8100.

The demo-phase instructions (the old `workforceos.db`, `browser-test.env` and its reset) were removed when the old
databases were deleted on 2026-12-13 with the owner's approval. They are in git history (commit `d012894`).

## Commit history (milestones)
- `9a31652` chore: establish WorkforceOS backend foundation
- `1d92746` feat: add demo seed data and safe demo-only reset
- `87cefcf` feat: add read APIs for dashboard, organization, employees and agents
- `b5c51c7` feat: add frontend shell, dashboard, employees and agents pages
- `f316fe2` feat: add provider-independent AI layer with offline demo provider (Day 2 M1)
- `b04b473` feat: add keyword/template workforce planner and projects API (Day 2 M2)
- `197ad46` feat: add deterministic, explainable allocation engine (Day 2 M3)
- `f86a09c` feat: add manager approval and projects UI (Day 2 M4)
- `c655951` feat: add safe AI agent execution with permission-checked tools (Day 2 M5)
- `19d14ee` feat: add task workflow, manager reviews and task board (Day 2 M6)
- `0eb8adf` feat: add evidence-based task evaluations with manager review (Day 3 M7)
- `0a215c0` feat: add organizational memory with lessons, search and agent learning (Day 3 M8)
- `df3c5e9` feat: add managers-only audit log page and private activity filtering (Day 3 M9)
- `173fa1a` fix: security review: isolation and permission sweeps, hardening (Day 3 M10)
- `2e5c4a3` docs: add Windows setup README and AI provider guide, verified from a fresh clone (Day 3 M11)
- `cf31167` docs: add timed demo script with reset and fallback instructions (Day 3 M12)
- `c67d2f9` docs: record full browser rehearsal and fix demo script wording (Day 3 M13)
- `568f787` docs: fix demo startup to use browser-test.env and remove unsafe database copy (release review), the first commit pushed to GitHub (2026-11-18)
- docs: record the first push to GitHub
- `8bcfc96` feat: real accounts, workspaces, invite keys, roles and plans (AgentAxis P1/P2 backend)
- `143d5a2` feat: accounts and workspace screens: log in, sign up, invites, roles, plan (AgentAxis P4)
- `ebb0111` refactor: clean up to the proposal's idea: remove AI agents, approvals, evaluations and the planner (AgentAxis R1)
- `a3768af` refactor: remove every remaining trace of AI agents (AgentAxis R1 follow-up)
- `9a7057e` feat: public landing page; the workspace home moves to /dashboard (AgentAxis R2, step 1)
- `246ef26` chore: the old WorkforceOS demo databases were deleted (owner approved); docs updated
- `a5d4cd2` feat: the whole app redesigned: design system, dark mode, command palette, toasts, page transitions (AgentAxis R2)
