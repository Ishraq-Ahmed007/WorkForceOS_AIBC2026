# Demo script (about 7 minutes)

A step-by-step script for presenting WorkforceOS live: what to click, what to say, and what the audience should see.
It covers the 8 core steps, from a plain-English goal to a saved lesson, plus an opening and a close.

> **Every expected result below was checked** by running this exact path against a freshly reset demo database:
> first through the API (M12), then click by click in the browser in the full rehearsal (M13,
> [docs/REHEARSAL.md](REHEARSAL.md)). The recommendations and scores are deterministic: after a reset, the same goal
> gives the same result. Only dates and ids depend on the day.

**Contents:** [Before you start](#before-you-start-15-minutes-before) · [The script](#the-script) ·
[Timing summary](#timing-summary) · [Reset to a clean state](#reset-to-a-clean-state) ·
[If something goes wrong](#if-something-goes-wrong) · [Likely questions](#likely-questions)

---

## Before you start (15 minutes before)

### Which database?
* **On a fresh clone** (the README setup): `backend\workforceos.db`, after `alembic upgrade head` and `app.seed`.
* **On the project owner's machine:** use the **browser-test copy** (`backend\workforceos.browser-test.db`). The
  original `backend\workforceos.db` is **not migrated** and must **never be reset** (its seeded data is kept as it
  is). See [docs/MIGRATIONS.md](MIGRATIONS.md).

> ⚠️ **On the owner's machine, always start the backend with `--env-file browser-test.env`** (command below). The
> plain README command uses `workforceos.db`, the un-migrated original: the dashboard and even `/api/health` still
> look fine, but **creating a project fails** with "Something went wrong", and so does the Memory page.

### Starting the servers

**Backend, on the owner's machine** (PowerShell window 1, run from the `backend` folder):
```powershell
cd backend
.venv\Scripts\python -m uvicorn app.main:app --port 8000 --env-file browser-test.env
```
The first lines must include `Loading environment from 'browser-test.env'`. If they don't, stop the backend
(Ctrl + C) and start it again with this exact command.

**Backend, on a fresh clone:** the README command, `.venv\Scripts\python -m uvicorn app.main:app --port 8000`
(run from `backend`).

**Frontend, everywhere** (PowerShell window 2): `cd frontend`, then `npm run dev`.

### Checklist
1. **Reset to a clean state** (see [Reset to a clean state](#reset-to-a-clean-state)). This makes the recommendations
   match this script exactly.
2. **Start the backend and frontend** with the commands in [Starting the servers](#starting-the-servers).
3. **Health check:** open <http://localhost:8000/api/health>. It must show `"status":"ok"` and `"mode":"demo"`.
   Then open **Memory** in the app: after a reset it shows the search box and *"No lessons match these filters
   yet."* A red **"Something went wrong"** box there means the backend is on the wrong database (see the warning
   above).
4. **Open <http://localhost:3000>** in a clean browser window (no other tabs). Zoom to about 110–125% so the room can
   read it. The switcher in the top bar must say **Manager: Elena Petrova**. (The app remembers the last user you
   picked, even in a new tab, so check this after every rehearsal.)
5. **Prepare the goal text** in a note so you can paste it:
   `Launch a partner API with docs and a test plan, and deploy it to production`
6. **Pick the deadline:** about **10 days after the demo date**. (A future deadline gives the evaluation real
   timeliness evidence.)
7. **Fallback ready:** the rehearsal screenshots, and your backup screen recording once you've made it, are open in
   another window (see [If something goes wrong](#if-something-goes-wrong)).
8. **No Wi-Fi needed.** Everything runs offline in Demo AI mode. Turn off notifications.

---

## The script

Each step lists **Do** (clicks), **Say** (suggested words) and **See** (what the audience should notice).

### 0. Opening: the dashboard (0:30)
**Do:** start on **Dashboard** as *Manager: Elena Petrova*.

**Say:** "WorkforceOS is an operating system for teams where people and AI agents work together. This is Nova
Software: 15 people and 4 AI agents. I'm Elena, the manager. Notice the *Demo AI mode* badge: today everything runs
offline from deterministic templates, so what you see is reproducible."

**See:** KPI cards (15 employees, 4 AI agents), workload by department, *Pending approvals: nothing waiting*, recent
activity. The **Demo AI mode** badge in the top bar.

### 1–2. Plan a project from plain English (1:00)
**Do:** **Projects → New project**. Paste the goal. Click the **Deadline** field and type the date as digits, month
first (for example `11272026` for 27 November 2026), or pick it with the calendar icon. Click **Plan project**.

**Say:** "I describe what I want in one sentence. WorkforceOS turns it into tasks with the skills, hours and priority
each one needs. In demo mode the planner matches keywords to task templates, and it says so: it's not pretending to
be a language model."

**See:** the project page with **6 tasks, all unassigned**, the note *"Demo planner: keyword/template matching (not a
language model)"*, and the stage **Awaiting manager approval**. The tasks:

| Task | Skills |
|---|---|
| Clarify requirements and acceptance criteria | Product Management, Technical Writing |
| Design REST API and data model | API Design, PostgreSQL |
| Implement backend services | Python, FastAPI |
| Write test plan and test cases | Testing/QA, Test Automation |
| Write user and API documentation | Technical Writing |
| Prepare deployment pipeline | DevOps, Docker |

### 3. Explainable human and AI recommendations (1:00)
**Do:** scroll to the formula box, then to **Implement backend services**. Point at the three candidates.

**Say:** "For each task it ranks people *and* AI agents with one published formula: 55% skill match, 25% capacity
left, 20% availability. Every score is broken down and explained. It never uses past evaluations or personal
attributes. For backend services it recommends Diego; Aisha is a close second."

**See (expected recommendations after a reset):**

| Task | Recommended | Alternatives |
|---|---|---|
| Clarify requirements | Mei Lin 0.88 | SpecWriter Agent 0.85, Elena Petrova 0.77 |
| Design REST API | Priya Sharma 0.69 | Diego Martinez 0.57, Tomás García 0.56 |
| **Implement backend services** | **Diego Martinez 0.74** | **Aisha Okonkwo 0.67**, Tomás García 0.52 |
| Write test plan | Ben Oduya 0.85 | QA Planner Agent 0.85, Fatima Al-Sayed 0.83 |
| Write documentation | **DocsWriter Agent** 0.86 | SpecWriter Agent 0.86, Mei Lin 0.80 |
| Prepare deployment pipeline | **Release Assistant Agent** 0.84 | Arjun Patel 0.82 |

Each card shows the explanation sentence and the breakdown (*Skill match · Capacity left · Availability*), plus how
many candidates were considered or excluded and why.

### 4. The manager decides, and can override (0:45)
**Do:** on **Implement backend services**, set **Assign to** to *Alternative #2: Aisha Okonkwo*. Type the reason
`Aisha is building full-stack experience`. Click **Approve 6 assignments**.

**Say:** "Nothing is assigned until a manager approves. I can accept the recommendation or override it, but an
override needs a reason, and it's recorded."

**See:** the Approve button stays disabled until the reason is typed (*"Add a reason for each override."*). After
approving: *"Approved by Elena Petrova … The tasks are assigned."* Two tasks are now assigned to AI agents.

> Don't assign anything to **Elena Petrova**: nobody may review their own work, and Elena is the only manager.

### 5. AI agents work safely (1:00)
**Do:** on the project page, click **Run all ready AI agent tasks (2)**. Scroll to **Write user and API
documentation**, then to **Prepare deployment pipeline**.

**Say:** "Agents act only through fixed, permission-checked tools. They never run code. The DocsWriter Agent read
the task, checked the organization's memory, saved a document and handed the task to human review. The Release
Assistant wanted to *deploy*. That's a sensitive tool, so it was **not executed**: it waits for me."

**See:**
* DocsWriter Agent: run **Finished**, task **In review**. Click **Steps (5)** to show *read_task_context →
  search_memory → generate_work_product → save_task_artifact → update_task_status*, and click **Document: Working
  document…** to open it (its second line says it came from a template, not a language model). Both are collapsed
  until clicked.
* Release Assistant Agent: run **Waiting for human approval**, and the amber box *"asked to use the sensitive tool
  request_deployment. **It was not executed.**"* Click **Steps (6)**: step 5 says *request_deployment: not executed:
  needs approval*. The request also appears under **Pending approvals** on the dashboard (its link opens the project
  page at the top; scroll down to *Prepare deployment pipeline*).

**Do:** click **Approve request**.

**See:** *"Approved and recorded. WorkforceOS does not perform real deployments in this MVP, so nothing was
executed."* **Say:** "Human approval is recorded, and in this MVP nothing real is ever deployed."

### 6. A person does their task; the manager reviews it (1:00)
**Do:** switch the top bar to **Employee: Aisha Okonkwo**. Open **Tasks**. On *Implement backend services* click
**Start work**, type `Endpoints done; load-tested the submit endpoint.` and click **Submit for review**.

**Say:** "As an employee, Aisha sees only what an employee should: Aisha can start and submit their own tasks, and
there's no audit log in the menu."

**Do:** switch back to **Manager: Elena Petrova**. On **Tasks**, in the *In review* column, on *Implement backend
services*: rating **4 · Good**, comment `Clean API, well tested.`, lesson learned
`Load-test the feedback submit endpoint early; batching writes kept latency low.`, then **Accept work**.

**Say:** "The review is the evidence. A rating, a comment, and an optional lesson for the whole organization."

**See:** the task moves to **Done**. (The *In review* column also shows the two agents' work and a seeded task,
*Regression test v2.1*; Aisha's card is the first one.)

### 7. An evidence-based evaluation, waiting for a human (0:45)
**Do:** open **Evaluations**.

**Say:** "Accepting the work created an evaluation of *this task*, not of the person. Every score cites its evidence.
Where there's no evidence it says *insufficient evidence* instead of guessing. It never uses speed, output length or
personal attributes, and it's a recommendation: I have to accept, adjust or dismiss it. Only managers and Aisha can
see it."

**See:** *Aisha Okonkwo · Implement backend services · Pending manager review · Overall 90%*, with:
* **Quality** 80%: *"The reviewer rated the accepted work 4/5."*
* **Timeliness** 100%: *"Accepted on <today>, on or before the due date <deadline>."*
* **Rework** 100%: *"Accepted without being sent back."*

**Do:** click **Accept evaluation**. (Optionally show **Adjust score**, which requires a reason.)

### 8. Organizational memory (0:30)
**Do:** open **Memory**, type `load test`, click **Search**.

**Say:** "Accepted work becomes a lesson the whole organization, and the AI agents, can search. Secrets and contact
details are removed automatically. Only *accepted* work becomes memory, and each lesson links back to its source."

**See:** **Lesson: Implement backend services** with its project, skills (Python, FastAPI), takeaway and the matched
words.

### 9. Close: the audit log (0:30)
**Do:** open **Audit log**.

**Say:** "And every step is on the record, in plain language: who planned, who approved and overrode, what each
agent did, the sensitive request and its approval, the review, the evaluation and the lesson. It's read-only and
managers-only. Each organization's data is isolated; that's tested on every API route."

**See:** newest first: *Elena Petrova accepted the evaluation of 'Implement backend services'*, *A lesson was
saved…*, *An evaluation … was created (90%)*, *Elena Petrova accepted 'Implement backend services' (rating 4/5)*,
*Aisha Okonkwo submitted…*, *Aisha Okonkwo started…*, *Elena Petrova approved the sensitive tool request
request_deployment…*, each agent tool call (including *asked to use the sensitive tool request_deployment…; not
executed*), and *approved 6 assignments…, 1 overridden* with *assigned 'Implement backend services' to Aisha Okonkwo
(override)*.

**Closing line:** "Plan, recommend, approve, execute safely, review, evaluate responsibly, remember. People stay in
charge at every step."

---

## Timing summary

| # | Step | Core feature | Time | Running total |
|---|---|---|---|---|
| 0 | Dashboard | Dashboards | 0:30 | 0:30 |
| 1–2 | Plan a project | Natural-language planning | 1:00 | 1:30 |
| 3 | Recommendations | Explainable allocation | 1:00 | 2:30 |
| 4 | Override + approve | Manager approval | 0:45 | 3:15 |
| 5 | Agents + sensitive request | Safe agent execution | 1:00 | 4:15 |
| 6 | Employee work + review | Task workflow | 1:00 | 5:15 |
| 7 | Evaluation | Evidence-based evaluation | 0:45 | 6:00 |
| 8 | Memory search | Organizational memory | 0:30 | 6:30 |
| 9 | Audit log | Audit and isolation | 0:30 | 7:00 |

**Short on time?** In step 5, skip opening the DocsWriter's *Steps* and *Document* and go straight to the Release
Assistant's **Approve request** on the project page (the dashboard only links to the request; it has no Approve
button). Skip the optional *Adjust score* in step 7. **Never skip** step 4's override: step 6 needs Aisha to have a
task.

---

## Reset to a clean state

The reset deletes **everything** in the two demo organizations (projects, tasks, evaluations, lessons and audit
history created while testing) and seeds them again. It needs `--yes`, works only on SQLite, and leaves other
organizations alone. Run it in a **new PowerShell window**, with the backend **stopped**.

**On a fresh clone (`workforceos.db`):**
```powershell
cd backend
Copy-Item workforceos.db workforceos.before-demo.db          # backup first
.venv\Scripts\python -m app.seed --reset                     # dry run: shows the path and what would be deleted
.venv\Scripts\python -m app.seed --reset --yes               # deletes and re-seeds the demo organizations
```

**On the owner's machine (browser-test copy only, never the original):**
```powershell
cd backend
Copy-Item workforceos.browser-test.db workforceos.browser-test.before-demo.db   # backup first
$env:DATABASE_URL = "sqlite:///./workforceos.browser-test.db"                # this window only
.venv\Scripts\python -m app.seed --reset                     # check the "Database:" line names the browser-test copy
.venv\Scripts\python -m app.seed --reset --yes
Remove-Item Env:DATABASE_URL                                 # back to normal
```

**Always read the first line of the output** (`Database: …`) before adding `--yes`. If it names
`workforceos.db` on the owner's machine, **stop**.

Then start the backend again with the right command from [Starting the servers](#starting-the-servers) (on the
owner's machine: with `--env-file browser-test.env`) and repeat the [checklist](#checklist) from step 3.

---

## If something goes wrong

**Stay calm and narrate.** Nothing in the demo depends on the network, and every action is a single transaction:
a failed click changes nothing, so it is safe to try again once.

| Symptom | What to do on stage |
|---|---|
| A button shows an error, or nothing happens | Wait two seconds, then refresh the page (F5). The state is saved; continue from where it shows you |
| "Already decided" / conflict message | The click was sent twice. Refresh: it was done once, which is the point of the safeguard |
| The page says it can't reach the API | The backend window was closed. Restart it from `backend` and refresh. **Owner's machine:** `.venv\Scripts\python -m uvicorn app.main:app --port 8000 --env-file browser-test.env`. Fresh clone: the same without `--env-file browser-test.env` |
| Pages load, but creating a project fails ("Something went wrong") or Memory shows a red "Something went wrong" box | The backend is on the un-migrated original database: it was started without `--env-file browser-test.env`. Stop it (Ctrl + C) and restart it with the owner's-machine command above. Nothing was saved by the failed attempt |
| Recommendations differ from this script | The database wasn't reset. Carry on: the explanations are still correct. In step 4, pick *Aisha Okonkwo* from the **Assign to** list (all employees are listed) |
| Aisha has no task in step 6 | The override in step 4 was skipped. As Manager, use a different human task: click **Start work** and **Submit for review** on someone's behalf (recorded as such), then review it |
| The dashboard is empty / "unknown user" | The demo data is missing: stop, run the reset, restart. If there's no time, switch to the fallback |
| Anything else, or less than 2 minutes left | Switch to the **backup recording** and narrate over it with this script |

**Fallback materials:**
* **Screenshots** of every step from the full rehearsal are in [docs/rehearsal/](rehearsal/) (listed in
  [docs/REHEARSAL.md](REHEARSAL.md)).
* **A screen recording** of the whole script still has to be made by the presenter (Windows: **Win + Alt + R** with
  the Xbox Game Bar, or the Snipping Tool's video mode). Keep it on the presenting laptop, not online.

---

## Likely questions

| Question | Short answer |
|---|---|
| Is this a real AI model? | Not in the demo. Demo AI mode uses deterministic templates and says so. A real provider plugs in behind the same interface, but it needs the owner's approval ([docs/AI_PROVIDERS.md](AI_PROVIDERS.md)) |
| How is the score calculated? | 0.55 × skill match + 0.25 × capacity left + 0.20 × availability; over-capacity candidates go last ([docs/ALLOCATION.md](ALLOCATION.md)) |
| Can an agent do something dangerous? | Agents only call fixed backend functions on their allow list; sensitive ones wait for a human; no code is run ([docs/AGENT_SAFETY.md](AGENT_SAFETY.md)) |
| Isn't evaluating people risky? | Each evaluation covers one task, cites its evidence, says "insufficient evidence" instead of guessing, is private, and a manager must decide ([docs/EVALUATIONS.md](EVALUATIONS.md)) |
| Do agents learn from memory? | Yes: agents search the organization's lessons before writing ([docs/MEMORY.md](MEMORY.md)) |
| Can one company see another's data? | No. The backend decides the organization; every API route is tested with a second organization ([docs/SECURITY_REVIEW.md](SECURITY_REVIEW.md)) |
| Is the login real? | No, it's a demo switcher. Real sign-in is listed as the first production gap ([README](../README.md#security-limits)) |
