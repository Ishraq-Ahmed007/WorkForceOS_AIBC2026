# How work moves from "To do" to "Done"

```
To do ──Start──▶ In progress ──Submit──▶ In review ──Accept──▶ Done
                      ▲                       │
                      └──── Send back ────────┘
```

Work can only start in a project whose assignments a manager has approved.

## Who can do what

| Step | A person's task | An AI agent's task |
|---|---|---|
| Start | The assignee, or a manager on their behalf | A manager clicks "Run AI agent" |
| Submit for review | The assignee, or a manager on their behalf (optional note) | The agent hands its work to review itself |
| Review (accept or send back) | **Managers only, never their own work** | Managers only |
| After "send back" | Returns to "In progress" for the assignee | Returns to "To do"; the next run receives the reviewer's comment |

* When a manager acts for someone, the audit log records who clicked and for whom. A note written by a
  manager starts with "Recorded by … on behalf of …".
* An AI agent can never mark its own work "Done". A human always reviews it.
* When every task of a project is accepted, the project is marked **completed**.

## Reviews

A review has a **rating from 1 to 5**, an optional **comment** and an outcome: **accepted** or **sent back
for rework**. Sending work back needs a comment that says what should change, and it counts on the task
("Sent back 1×").

Reviews are **evidence for task-specific evaluations**. They are not employment decisions.

### Who can see a review

| Viewer | Sees |
|---|---|
| Managers | Everything |
| The person whose work was reviewed | Everything about their own reviews |
| Other employees | Only whether the work was accepted or sent back. **No rating, no comment.** |
| Anyone in the organization | Reviews of AI agents (agents are not people) |

## Safety against mistakes

* Every step only works from the right state. A double click, a retry or an outdated page gets a
  "409 Conflict" and changes nothing (the status change is one conditional database update).
* A step is saved completely or not at all. If something fails halfway, everything is rolled back.
* Other organizations can't see or change any of this (their requests get "404 Not found").
* Every start, submission, review and project completion is written to the audit log.
