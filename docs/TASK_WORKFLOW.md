# How work moves from "Unassigned" to "Done"

```
Unassigned ──Assign──▶ To do ──Start──▶ In progress ──Submit──▶ In review ──Accept──▶ Done
                                             ▲                       │
                                             └──── Send back ────────┘
```

Tasks are added to a project by hand (title, skills, hours, priority, due date). Work only happens in an
**active** project; once every task is accepted the project is **completed** and becomes read-only.

## Who can do what

| Step | Who | Permission |
|---|---|---|
| Add a task, refresh suggestions | People who manage projects | `projects.manage` |
| Assign a person | People who manage projects | `projects.manage` |
| Start | The assignee, or a reviewer on their behalf | own task, or `tasks.review` |
| Submit for review (optional note) | The assignee, or a reviewer on their behalf | own task, or `tasks.review` |
| Review (accept or send back) | Reviewers, **never their own work** | `tasks.review` |
| After "send back" | The task returns to "In progress" for the assignee | |

* When a reviewer acts for someone, the audit log records who clicked and for whom. A note written for
  someone else starts with "Recorded by … on behalf of …".
* When every task of a project is accepted, the project is marked **completed**.

## Assigning

Each unassigned task shows up to three suggested people with a score and an explanation
([ALLOCATION.md](ALLOCATION.md)). Suggestions never assign anyone. A person with `projects.manage` either
clicks **Assign** next to a suggestion or picks anyone else in the workspace (optionally saying why).

* Choosing the **top** suggestion is recorded as `recommended`. Choosing anyone else (another suggestion or
  someone who wasn't suggested) is recorded as an `override`, with the reason if one was given.
* The suggestions of that task are closed: the chosen person's becomes "chosen", the top one "someone else
  was chosen" if it wasn't picked, the rest "not chosen".
* People who are unavailable (availability 0) or from another workspace can't be assigned.
* A task can be assigned once. A second click or an outdated page gets "409 Conflict".

## Reviews

A review has a **rating from 1 to 5**, an optional **comment** and an outcome: **accepted** or **sent back
for rework**. Sending work back needs a comment that says what should change, and it counts on the task
("Sent back 1×"). Accepting can include a **lesson learned**, which becomes part of organizational memory
([MEMORY.md](MEMORY.md)).

### Who can see a review

| Viewer | Sees |
|---|---|
| Reviewers (`tasks.review`) | Everything |
| The person whose work was reviewed | Everything about their own reviews |
| Everyone else in the workspace | Only whether the work was accepted or sent back. **No rating, no comment.** |

Ratings are never used to suggest people for future work.

## Safety against mistakes

* Every step only works from the right state. A double click, a retry or an outdated page gets a
  "409 Conflict" and changes nothing (each change is one conditional database update).
* A step is saved completely or not at all. If something fails halfway, everything is rolled back.
* Other workspaces can't see or change any of this (their requests get "404 Not found").
* Every task creation, assignment, start, submission, review and project completion is written to the audit log.
