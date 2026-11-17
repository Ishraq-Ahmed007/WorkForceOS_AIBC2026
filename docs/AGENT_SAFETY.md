# How WorkforceOS keeps AI agents safe

An AI agent in WorkforceOS is an "AI employee" (for example the *DocsWriter Agent*). It can be assigned
tasks like a person. This page explains what an agent can and cannot do, and why.

## The short version

* An agent can only act through a small set of **tools that we wrote**. It cannot run code, shell
  commands or database queries, and it cannot reach the internet.
* Each agent has an **allow list**. A tool that is not on the list is refused.
* A run is tied to **one task in the agent's own organization**. Tools have no way to name another
  task, project or organization.
* **Sensitive tools never run.** They create a request that a manager must approve or reject.
* An agent can finish its task as **"In review", never "Done"**. A human reviews the result.
* **Everything is recorded**: every step of every run, and every decision, in the audit log.

## The tools

| Tool | What it does | Sensitive? |
|---|---|---|
| `read_task_context` | Reads the agent's own task, the project goal and the titles of the other tasks | No |
| `search_memory` | Searches the organization's lessons learned | No |
| `save_task_artifact` | Saves a **text** document (specification, test plan or document) on the agent's own task | No |
| `update_task_status` | Moves the agent's own task to "in progress" or "review" (not "done") | No |
| `request_deployment` | Asks for a deployment | **Yes: never executed** |

Saved documents are plain text. They are displayed, never executed.

## What happens in a run

A manager starts a run (employees cannot). The project's assignments must already be approved.

1. `read_task_context`
2. `search_memory`
3. The AI proposes a document, and optionally asks for further tool calls
4. `save_task_artifact`
5. Any tool calls the AI asked for, each checked like every other call
6. `update_task_status` → "review"

Every call goes through the same four checks, in this order
([`backend/app/ai/tools/registry.py`](../backend/app/ai/tools/registry.py)):

1. Does the tool exist? If not: **denied**.
2. Is it on this agent's allow list? If not: **denied**.
3. Do the agent, the task and the run belong to the caller's organization? If not: **denied**.
4. Is the tool sensitive? Then it is **not executed**; an approval request is created.

The AI's wishes are treated as untrusted. In a test, a (fake) model asks the DocsWriter Agent for a
production deployment, a tool called `delete_database` and to mark its own task "done". All three are
refused and logged, and the run still finishes normally.

## Sensitive tools and human approval

When the *Release Assistant Agent* asks for `request_deployment`:

* nothing is deployed, and the run shows **"Waiting for human approval"**,
* the request appears in the manager's pending approvals,
* a manager approves or rejects it (a rejection needs a reason); employees cannot,
* a second click changes nothing (the request can only be decided once).

**This MVP performs no real deployments.** Approving only records the decision.

## When something goes wrong

If a step fails, everything the run changed is rolled back: the saved document, the status change and
any approval request. The run is kept as **"Failed"** with the reason, and the task returns to "To do"
so it can be run again. A task can't be started twice: only one start request can claim it.

## Review of an agent's work

A manager reviews the agent's document like anyone else's work (see [TASK_WORKFLOW.md](TASK_WORKFLOW.md)).
If it is sent back, the task returns to "To do" and the agent can be run again. The reviewer's comment is
passed to the next run and listed in the new document.

## Honest labelling

In **Demo AI mode** (the default, used when no AI provider is configured) documents come from **fixed
templates** filled with the task and project details. They are **not written by a language model**.
The second line of every such document says so, and the run shows the label
"Demo AI mode: fixed template (not a language model)". The label is taken from the provider that was
actually used, never from what a model claims.
