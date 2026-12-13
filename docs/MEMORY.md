# Organizational memory

AgentAxis remembers what a workspace learned from **accepted** work, so the team doesn't solve the same
problem from scratch twice. (Later, "Ask why" answers will link to these records; see the structure PDF.)

## Where lessons come from

* A lesson is saved **only when a reviewer accepts finished work**, in the same step as the acceptance. Work
  that is sent back, still open or never reviewed creates nothing.
* **One lesson per task.** The database itself enforces this (a unique index on organization + source task), so
  two requests at the same moment still produce one lesson: the second is rejected by the database and gets the
  saved one back.
* For work accepted before this feature, a member with `memory.manage` can click **"Save lesson to memory"** on the task.

Each lesson stores its **workspace, source task, project and creation date**.

## What a lesson contains, and what it never contains

Lessons are visible to **everyone in the workspace**, so they only hold shareable facts:

| Included | Never included |
|---|---|
| Project title, the first line of its description, task title, required skills | Ratings or scores of a person |
| What was delivered (document titles and their section headings) | Review comments (they are private) |
| An optional **"Lesson learned"** written by the accepting reviewer | People's names; the text of completion notes |
| | API keys, passwords, tokens, emails, phone numbers |

Before anything is stored, a filter replaces API keys (`sk-…`, `ghp_…`, `AKIA…`), values after
`password` / `token` / `secret` / `api key`, email addresses and phone numbers with `[redacted]`. No filter can
find every personal detail in free text, so the "Lesson learned" box warns that it is shared with the whole
workspace, and lessons can be **archived**.

A lesson is assembled by a fixed template (not a language model), and says so.

## Search

The search sits behind a replaceable interface (`MemorySearch`). Today's implementation is a keyword ranker that
works the same on SQLite and PostgreSQL:

* The query is split into words of 3+ letters; common words ("the", "and", …) are ignored; "tests" also matches "test".
* Each word scores **3** in the title, **2** in the source task's skills, **1** in the lesson text.
* A lesson that matches **every** word gets +2.
* Results are sorted by score, then newest. Each result shows the words it matched.
* If nothing matches, the page says so plainly (no random results).

Filters: project, skill, date range, and (with `memory.manage`) archived lessons.

A full-text index (SQLite FTS5 or PostgreSQL `tsvector`) can replace the ranker later without changing callers.

## Workspace isolation

Every query includes `org_id = <the caller's workspace>`, which the backend takes from the login session, never
from the request. Tests check both directions (Nova never sees Orbit's lessons and vice versa).

## Who can do what

| Action | Who |
|---|---|
| Search and read lessons | Everyone in the workspace (archived ones: `memory.manage` only) |
| Create a missing lesson for accepted work | `memory.manage` |
| Archive / restore a lesson (with a reason) | `memory.manage` |

Archived lessons are hidden from search, but kept. Every creation, archive and restore is in
the audit log.

## API

* `GET /api/memory?q=&project_id=&skill=&kind=&created_from=&created_to=&include_archived=`
* `POST /api/tasks/{id}/lesson`: create the lesson of an accepted task (returns the existing one if it already exists)
* `POST /api/memory/{id}/archive`, `POST /api/memory/{id}/restore`: body `{"reason": "..."}`
* `POST /api/tasks/{id}/review` accepts an optional `"lesson"` text when the outcome is `accepted`
