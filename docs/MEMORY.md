# Organizational memory

WorkforceOS remembers what the organization learned from **accepted** work, so people and AI agents don't
solve the same problem from scratch twice.

## Where lessons come from

* A lesson is saved **only when a manager accepts finished work**, in the same step as the acceptance. Work
  that is sent back, still open or never reviewed creates nothing.
* **One lesson per task.** The database itself enforces this (a unique index on organization + source task), so
  two requests at the same moment still produce one lesson: the second is rejected by the database and gets the
  saved one back.
* For work accepted before this feature, a manager can click **"Save lesson to memory"** on the task.

Each lesson stores its **organization, source task, project and creation date**.

## What a lesson contains, and what it never contains

Lessons are visible to **everyone in the organization** and to **AI agents**, so they only hold shareable facts:

| Included | Never included |
|---|---|
| Project title and goal, task title, required skills | Ratings, evaluations or scores of a person |
| What was delivered (document titles and their section headings) | Review comments on a **person's** work (they are private) |
| Feedback on an **AI agent's** work (agent reviews are open anyway) | People's names; the text of completion notes |
| An optional **"Lesson learned"** written by the accepting manager | API keys, passwords, tokens, emails, phone numbers |

Before anything is stored, a filter replaces API keys (`sk-…`, `ghp_…`, `AKIA…`), values after
`password` / `token` / `secret` / `api key`, email addresses and phone numbers with `[redacted]`. No filter can
find every personal detail in free text, so the "Lesson learned" box warns managers that it is shared
organization-wide, and managers can **archive** a lesson.

In Demo AI mode a lesson is assembled by a fixed template, and says so.

## Search

The search sits behind a replaceable interface (`MemorySearch`). Today's implementation is a keyword ranker that
works the same on SQLite and PostgreSQL:

* The query is split into words of 3+ letters; common words ("the", "and", …) are ignored; "tests" also matches "test".
* Each word scores **3** in the title, **2** in the source task's skills, **1** in the lesson text.
* A lesson that matches **every** word gets +2.
* Results are sorted by score, then newest. Each result shows the words it matched.
* If nothing matches, the page says so plainly (no random results).

Filters: project, skill, date range, and (for managers) archived lessons.

A full-text index (SQLite FTS5 or PostgreSQL `tsvector`) can replace the ranker later without changing callers.

## Organization isolation

Every query includes `organization_id = <the caller's organization>`, which the backend takes from the logged-in
demo user, never from the request. The same applies to AI agents: their `search_memory` tool searches the
organization of the run, and the tool's arguments can't name another organization. Tests check both directions
(Nova never sees Orbit's lessons and vice versa).

## AI agents learn from accepted work

When an agent starts a task, it searches memory with the task's title and skills and lists the most relevant
lessons in its document under **"Lessons from organizational memory"**, with where each lesson came from.

Example (verified in the browser): after the QA agent's test plan on *Partner API Launch* was sent back with
"Add performance and load scenarios" and then accepted with a lesson, the QA agent's test plan on the *next*
project automatically included both points.

In Demo AI mode the template **lists** the lessons; it doesn't reason about them. A real language model would
use them more deeply.

## Who can do what

| Action | Who |
|---|---|
| Search and read lessons | Everyone in the organization (archived ones: managers only) |
| Create a missing lesson for accepted work | Managers |
| Archive / restore a lesson (with a reason) | Managers |

Archived lessons are hidden from search and from AI agents, but kept. Every creation, archive and restore is in
the audit log.

## API

* `GET /api/memory?q=&project_id=&skill=&kind=&created_from=&created_to=&include_archived=`
* `POST /api/tasks/{id}/lesson`: create the lesson of an accepted task (returns the existing one if it already exists)
* `POST /api/memory/{id}/archive`, `POST /api/memory/{id}/restore`: body `{"reason": "..."}`
* `POST /api/tasks/{id}/review` accepts an optional `"lesson"` text when the outcome is `accepted`
