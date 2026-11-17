# Full demo rehearsal (Day 3, M13)

A click-by-click run of [the demo script](DEMO_SCRIPT.md) in the browser, on a freshly reset copy of the database,
covering the Manager, Employee and AI-agent workflows. Date: 17–18 November 2026.

**Result: all 9 script steps passed, and so did every extra check. No application bugs were found.** The rehearsal
found **six problems in the script's wording**, which are fixed. The affected steps were then repeated on a newly
reset database and passed. No application code was changed.

---

## How it was run, and what was simulated

Being exact about this matters, so here is how each kind of action was performed:

| Kind of action | How it was done |
|---|---|
| Clicking buttons, links, menu items, *Steps* and *Document* sections | **Real mouse clicks** in the app's browser pane, on the element itself |
| Typing the goal, reasons, notes, comments, lessons, search words | **Real keyboard typing** |
| Deadline (a date field) | **Real key presses** of the digits (typed text doesn't reach a date field; key presses do, as for a person) |
| Dropdowns (Assign to, Rating, the Manager/Employee switcher) | **Keyboard**: click the dropdown, close its popup, then arrow keys. A person would normally pick with the mouse; the result is the same `change` event |
| Checking what is on screen | Screenshots, plus **read-only** JavaScript and page-text reads to compare values exactly (for example all 17 candidates across the 6 tasks against the script's table). Scripts never clicked or changed anything in the UI |
| **Cross-organization check** | **Done by script, not in the UI.** The switcher has no Orbit user, so the checks were `fetch()` calls with `X-Demo-User: orbit-manager` from the browser page |

Other limits, honestly stated:
* The app's **browser pane was hidden** during the run, so you couldn't watch it live. While hidden, the pane
  sometimes stopped drawing; the tool then refused clicks until it drew again. Nothing was done another way while
  this happened.
* **Some early screenshots are cut off on the right** (the hidden pane captured 800 of the page's 1024 pixels at
  125% display scaling). Later screenshots are complete. Nothing in the app was cut off; only the capture.
* One **coordinate-based click missed** (screen scaling) and changed nothing; the step was redone by clicking the
  element itself. This was a tooling issue, not an app issue.
* **Timing** wasn't measured at human speed: the tool waits 1–3 seconds per step and every page responded within
  that. The script's 7-minute plan should be checked with a stopwatch in your own rehearsal.
* **Not done:** the screen recording for the fallback (needs you; see [Remaining for the presenter](#remaining-for-the-presenter)).
* **Not covered: the presenter's own start-up procedure.** The servers were started through the preview
  configuration (`.claude/launch.json`), which loads `browser-test.env`. The manual start command in the demo
  script did not, at the time, so on the owner's machine it would have used the un-migrated original and failed at
  step 1. The release review on 2026-11-18 found this and fixed the script; the corrected command was verified on a
  spare port. "No application bugs found" refers to the features tested here.

---

## Database safeguards

| Safeguard | Evidence |
|---|---|
| 1. Back up the browser-test copy first | `backend/workforceos.browser-test.db` → `backend/workforceos.browser-test.before-rehearsal.db` (copied only if the target didn't exist) |
| 2. Backup verified | SHA-256 of both: `694148C5CE799B9F043CF1FEFBF02A87F2354CC6E7BC30A9AB7904C72A5E179E` (**identical**); SQLite `integrity_check`: ok; revision `9bad84e2455e`; 4 projects. Re-checked at the end: still identical |
| 3. Original never touched | `backend/workforceos.db` hash `85946220FB27A93E…` and time `2026-11-16 17:35:40.548` unchanged before, between and after every reset; revision still `f0a4e7665e0b`. It was only read (hash, read-only revision query) |
| 4. Path verified before every destructive step | Each of the 3 resets ran the dry run first, parsed its `Database:` line and continued **only** if it was exactly `…/backend/workforceos.browser-test.db`; otherwise it aborted. `DATABASE_URL` was set for that one command and removed afterwards (checked) |
| 5. Preview servers stopped before each reset | Both preview servers stopped and port 8000 confirmed free before every reset (the reset script also refuses if port 8000 is in use) |
| Backend really used the copy | The running backend's command line: `uvicorn --env-file backend/browser-test.env …` |
| Backup kept | `workforceos.browser-test.before-rehearsal.db` is **kept** until you approve deleting it (git-ignored, not committed) |

Resets: **#1** before the rehearsal, **#2** before repeating the affected steps, **#3** at the end, so the copy is
clean and ready for your own rehearsal. (Side effect: the copy's company name had a manual "(browser-test copy)"
label; after the reset it is plain "Nova Software Inc.", as in the script.)

---

## Step-by-step results (first pass)

Screenshots are in [docs/rehearsal/](rehearsal/).

| # | Step | Result | What was verified | Screenshot |
|---|---|---|---|---|
| 0 | Dashboard | ✅ | 15 employees, 4 AI agents, 0 pending approvals, *Demo AI mode* badge, Manager: Elena Petrova | [00](rehearsal/00-dashboard.jpg) |
| 1–2 | Plan a project | ✅ | Goal typed, deadline 2026-11-27 by key presses; **6 tasks · 6 unassigned**, *Awaiting manager approval*, *Demo planner: keyword/template matching (not a language model)*, matched keywords *api, deploy, launch, production*, formula shown | [01](rehearsal/01-project-planned.jpg) |
| 3 | Recommendations | ✅ | **All 6 tasks' candidate lists match the script exactly** (names, ranks, scores); explanation sentence, breakdown (*Skill match 80% · Capacity left 40% · Availability 100%*) and exclusions shown | [03](rehearsal/03-recommendations.jpg) |
| 4 | Override + approve | ✅ | Aisha picked; **Approve disabled** and *"Add a reason for each override."* until the reason was typed; then *Approved by Elena Petrova… The tasks are assigned.*; all 6 assignees correct; 2 tasks to AI agents | [04a](rehearsal/04-override-to-aisha.jpg), [04b](rehearsal/04-approved.jpg) |
| 5 | AI agents | ✅ | DocsWriter: *Finished*, task *In review*, 5 steps all ok, document opens with the Demo AI notice. Release Assistant: *Waiting for human approval*, *"It was not executed."*, step 5 *request_deployment: not executed: needs approval*. Dashboard: **1 pending approval** linking to the project. **Approve request** → *"…nothing was executed"*, run *Finished*, step 7 *approved by a manager* | [05a](rehearsal/05-sensitive-request-blocked.jpg), [05b](rehearsal/05-agent-steps.jpg), [05c](rehearsal/05-agent-document.jpg), [05d](rehearsal/05-dashboard-pending-approval.jpg), [05e](rehearsal/05-deployment-approved.jpg) |
| 6 | Employee work + review | ✅ | As Employee: no *Audit log* in the menu; project page shows **no** review forms or Approve/Run buttons; board shows only Aisha's task; **Start work** → In progress; note typed; **Submit for review** → *In review, "Waiting for a manager's review"*. As Manager: rating 4 · Good, comment, lesson; **Accept work** → **Done** | [06a](rehearsal/06-employee-tasks.jpg), [06b](rehearsal/06-submitted-for-review.jpg), [06c](rehearsal/06-manager-review.jpg) |
| 7 | Evaluation | ✅ | *Pending manager review, Overall 90%*: quality 80% (rating 4/5), timeliness 100% (*on or before the due date 2026-11-27*), rework 100%; *"Recommendation only…"*. **Adjust score** opened: *Save adjustment* disabled without a reason. **Accept evaluation** → *Accepted by manager (Elena Petrova)* | [07a](rehearsal/07-evaluation-pending.jpg), [07b](rehearsal/07-evaluation-accepted.jpg) |
| 8 | Memory | ✅ | `load test` → *1 lesson*: *Lesson: Implement backend services*, source links, Python/FastAPI, the takeaway, *Matched: load, test · relevance 4* | [08](rehearsal/08-memory-search.jpg) |
| 9 | Audit log | ✅ | Every action in plain language, newest first: evaluation accepted, lesson saved, evaluation created (90%), review (4/5), Aisha submitted/started, sensitive request approved, each agent tool call (incl. *asked to use the sensitive tool…; not executed*), *approved 6 assignments… 1 overridden*, *assigned … to Aisha Okonkwo (override)* | [09](rehearsal/09-audit-log.jpg) |

## Extra checks (beyond the script)

| Area | Check | Result | Screenshot |
|---|---|---|---|
| Employee permissions | `/audit` opened directly by URL as Employee | ✅ *"available to managers only"* | — |
| Employee privacy | Employee's Evaluations page (before any evaluation) | ✅ *"You see evaluations of your own work and of AI agents."* | — |
| Agent review | Accept DocsWriter's work (5 · Excellent) | ✅ Done | — |
| Rework | *Send back for rework* disabled without a comment; sent Release Assistant's work back (2 · Needs work + comment) | ✅ Task to *To do*, *Sent back 1×*, hint *Run the AI agent from the project page* | — |
| Re-run | **Run AI agent again** | ✅ Run #3 → *In review*; the rework comment is shown; the sensitive request was blocked again | [x1](rehearsal/x1-agent-rework-rerun.jpg) |
| Reject | **Reject** the new deployment request (reason required: *Confirm rejection* disabled until typed) | ✅ *"rejected by Elena Petrova. Reason: … The tool was not executed."* | [x2](rehearsal/x2-deployment-rejected.jpg) |
| Agent evaluations | After accepting the reworked task (3 · Acceptable) | ✅ Release Assistant 78%: rework 70% (*Sent back 1 time*), **Reliability** 100% (*2 of 2 agent runs…*); DocsWriter 100%, 4 of 4 dimensions | — |
| Adjust | 75% with a reason | ✅ *"The system calculated 78%; the manager adjusted it to 75%."* + reason shown | [x3](rehearsal/x3-evaluation-adjusted.jpg) |
| Dismiss | Reason required (*Confirm dismissal* disabled until typed) | ✅ *Dismissed by manager (Elena Petrova). Reason: …* | — |
| AI Agents page | Run history and tools | ✅ DocsWriter 1 run 100%, Release Assistant 2 runs 100%, `request_deployment · needs approval` | [x4](rehearsal/x4-ai-agents.jpg) |
| Memory | All lessons | ✅ 3 lessons (Aisha's task and both agent tasks) | — |
| Lesson privacy | Full text of the lesson from Aisha's task | ✅ No name (*Done by: a team member*), no review comment, no personal note; only the manager's takeaway | — |
| Employee feed | Employee dashboard *Recent activity* after all reviews | ✅ No evaluation, review/rating or archive entries | — |
| Employee evaluations | After all decisions | ✅ Own evaluation and the agents' only; **no** decision buttons | — |
| **Isolation (script)** | As `orbit-manager`: projects, project 2, task 11, memory, evaluations, a cross-org review | ✅ `[]`, **404**, **404**, 0 results, `[]`, **404** (nothing changed) | — |
| Console | Fresh tabs visiting every page (11 page loads as Employee, 8 as Manager, including project, employee and lesson detail pages) | ✅ Manager: **no messages**. Employee: one `403`, which is the API correctly refusing the employee's audit request; no JavaScript errors | — |

---

## Problems found and fixed

| # | Problem | Type | Fix | Repeated? |
|---|---|---|---|---|
| 1 | The agents' tool steps are inside a collapsed **"Steps (5)/(6)"** section; the script implied they're visible | Script | Script says to click **Steps (5)** / **Steps (6)** | ✅ Pass 2 |
| 2 | Agent documents are collapsed (**"Document: …"**) | Script | Script says to click the document | ✅ Pass 2 |
| 3 | The script listed the deployment approval as the newest audit entry, but step 7 (accepting the evaluation) comes later | Script | Corrected order and expected entries | ✅ Verified in pass 1 data |
| 4 | Date entry: pasted or typed text doesn't fill a date field | Script | *"type the date as digits, month first (`11272026`), or use the calendar icon"* | ✅ Pass 2 (2026-11-28) |
| 5 | The dashboard's pending-approval link opens the project page at the top | Script | Script says to scroll to *Prepare deployment pipeline* | ✅ Pass 2 (scroll position 0, then approved) |
| 6 | The user switcher remembers the last user, even in a new tab | Script | Checklist: check it says *Manager* after every rehearsal | ✅ Seen in the console sweep |
| — | *In review* also shows the seeded *Regression test v2.1* | Script (clarity) | Script names it; Aisha's card is first | — |
| — | Fallback screenshots and recording | Script | Screenshots now exist ([docs/rehearsal/](rehearsal/)); the recording is the presenter's to make | — |

**Second pass** (after reset #2, following the corrected script): steps 1–5 repeated by real clicks. The deadline
was entered with key presses, **all 6 recommendation lists matched again** (on a different day), and the override and
approval worked. *Steps (5)*, *Document* and *Steps (6)* all opened and showed the expected content. The request was
approved via the dashboard link. Screenshots from this pass failed because the hidden pane wasn't drawing, so the
results were checked by reading the page.

---

## Automated checks (after the rehearsal)

| Check | Result |
|---|---|
| Backend tests (`pytest`) | **206 passed** |
| Frontend lint (`npm run lint`) | passed |
| TypeScript (`npx tsc --noEmit`) | passed, 0 errors |
| Production build (`npm run build`) | passed (14 routes) |

## Remaining for the presenter

1. **Record the fallback video** with the corrected script (Windows: **Win + Alt + R**), and keep it on the laptop.
2. **Time your own rehearsal** with a stopwatch against the 7-minute plan.
3. Before presenting, follow the [checklist](DEMO_SCRIPT.md#checklist). The browser-test copy is already freshly
   reset; check the switcher says *Manager*.
4. Decide when to delete `backend/workforceos.browser-test.before-rehearsal.db` (kept until you approve).
