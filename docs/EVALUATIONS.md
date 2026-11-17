# How WorkforceOS evaluates work

When a manager accepts a task in review, WorkforceOS creates an **evaluation of that one task**. It is built by
fixed rules from evidence that was recorded while the work happened. It uses **no AI**.

**An evaluation is a recommendation, not an employment decision.** A manager must review every one, and can
accept it, adjust the score (with a reason) or dismiss it (with a reason).

Code: [`backend/app/modules/evaluations/engine.py`](../backend/app/modules/evaluations/engine.py)

## What is measured

| Dimension | Evidence | How it is scored (0–100%) |
|---|---|---|
| **Quality** | The rating the reviewer gave the accepted work | rating ÷ 5 (4/5 → 80%) |
| **Timeliness** | Acceptance date vs. due date | On time → 100%; each day late costs 20% (never below 0) |
| **Rework** | Times the work was sent back before acceptance | 0 → 100%, 1 → 70%, 2 → 40%, 3 or more → 20% |
| **Reliability** (AI agents only) | The agent's runs on this task | Share of runs that did not fail |

Weights: people → quality 50%, timeliness 25%, rework 25%. AI agents → quality 40%, timeliness 20%,
rework 20%, reliability 20%.

**Every score cites its evidence**, for example "The reviewer rated the accepted work 4/5." or
"Sent back 1 time before acceptance."

## When evidence is missing

* A dimension without evidence is marked **"Insufficient evidence"**. It is never guessed. (Example: a task
  without a due date has no timeliness score.)
* The overall score is the weighted average of the dimensions that **do** have evidence.
* With **fewer than 2** dimensions that have evidence, there is **no overall score at all**: the evaluation
  says "Insufficient evidence". A manager can't invent one by adjusting it; they can accept or dismiss it.

## What is never used

Output length, speed, hours logged, lines of code and personal attributes. The task's estimated hours and
priority are shown as context only and don't change the score (tested). Evaluations are also **never used
for future task allocation** ([ALLOCATION.md](ALLOCATION.md)).

## Who can see an evaluation

| Viewer | Sees |
|---|---|
| Managers | All evaluations |
| The person evaluated | Evaluations of their own work |
| Other employees | Nothing (the project page only says one exists and is private) |
| Anyone in the organization | Evaluations of AI agents |

## The manager's review

* **Accept**: the evaluation stands.
* **Adjust**: the manager sets a different overall score and must give a reason. The system's original score
  is kept and shown beside it.
* **Dismiss**: the evaluation is set aside, with a reason.

A manager can't review an evaluation of their own work. Each evaluation can be decided only once (a second
click gets "409 Conflict"). The inputs used are stored with the evaluation, so it can be reproduced, and every
creation and decision is written to the audit log.
