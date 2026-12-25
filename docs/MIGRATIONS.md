# Database migrations and recovery

AgentAxis uses **Alembic** to change the database structure step by step. Each step ("revision") lives in
`backend/migrations/versions/`. The database records which revision it is at in the `alembic_version` table.

| Revision | What it does |
|---|---|
| `c07519022769` | Initial schema (17 tables) |
| `f0a4e7665e0b` | Organization `slug` (stable identifier for sample workspaces) |
| `9bad84e2455e` | Memory lessons: `memory_items.project_id`, `memory_items.archived`, one lesson per task |
| `10ba21cede44` | Accounts, sessions, roles, invite keys, plans, licence codes (P1/P2) |
| `2a88c9ab2354` | **R1 clean-up:** removes AI agents, approvals and evaluations; `projects.goal_text` becomes `description` |
| `6636efff6c52` | Removes the remaining AI-agent traces: agent documents, agent audit entries, lessons from agent work, and the "person or agent" columns |
| `777f3bc284d9` | Agent core: runs, steps and action cards |
| `1a396a16c7e6` | PromiseDesk: clients, client messages, commitments, and two new permissions for Manager roles |
| `4c1d7e92ab30` | Links a client message to its project and a commitment to its task |
| `8e5b20f4c1a7` | Records which AI model read a client message |
| `a3f61c08d5e2` | ChangeRelay: a client's follow-up messages and what they moved (new table only) |

All commands below run in `backend/`. The database is chosen by `DATABASE_URL` (default: `backend/agentaxis.db`).
**Always set `DATABASE_URL` explicitly** when you mean a database other than the default.

## Current status of the databases

| Database | Revision | Note |
|---|---|---|
| `agentaxis.db` (the product database) | `6636efff6c52` (**five migrations behind** the code) | Upgraded on 2026-12-13 with the owner's approval; backup `agentaxis.backup-before-r1.db` |
| `workforceos.db`, `workforceos.browser-test.db` and their backups | older | From the earlier WorkforceOS demo; deleted on 2026-12-13 with the owner's approval. |
| Temporary test databases | head | Created fresh by every test run |

## What `2a88c9ab2354` changes

* **Deletes** the tables `ai_agents`, `agent_runs`, `approval_requests` and `evaluations` with their rows.
* Tasks an AI agent owned become unassigned (and back to "To do" unless done); AI agents' suggestions are deleted.
* `projects.goal_text` is renamed to `description` (the text is kept); `projects.pipeline_stage` is dropped.
* The permission `evaluations.manage` is removed from every role.

Downgrade recreates the tables and columns **empty** (their rows are not restored) and gives `evaluations.manage`
back to roles named Admin or Manager. To get the rows back, restore the backup (below).

Tested on copies of real databases (`agentaxis.db` and the old browser-test database): upgrade, `alembic check`
(model and database match), downgrade, upgrade again. The originals were not changed.

## What `6636efff6c52` changes

After `2a88c9ab2354` only people own tasks, get suggestions and write task documents. This step removes what
AI agents left behind:

* **Deletes** documents written by AI agents, audit entries made by AI agents, about agent runs or assigning a task
  to an agent, and memory lessons learned from an AI agent's work. Everything people did is kept.
* Drops the columns that said "person or AI agent": `tasks.assignee_type`, `assignment_proposals.candidate_type`
  and `task_artifacts.produced_by_type`.

Downgrade adds the columns back with every row marked as a person's; deleted rows are not restored.
Covered by `tests/test_seed_reset.py::test_migration_removes_remaining_agent_traces`.

## Procedure: migrating a database safely

1. **Stop** the server that uses the database (close its window, or Ctrl+C).
2. **Back up** the file (`*.db` files are git-ignored, so the backup is never committed):
   ```powershell
   cd backend
   Copy-Item agentaxis.db agentaxis.backup-before-upgrade.db
   ```
3. **Rehearse** on a copy first:
   ```powershell
   Copy-Item agentaxis.db $env:TEMP\rehearsal.db
   $env:DATABASE_URL = "sqlite:///" + ("$env:TEMP\rehearsal.db" -replace '\\','/')
   .venv\Scripts\python -m alembic upgrade head
   Remove-Item Env:DATABASE_URL
   ```
4. **Apply** to the real file, naming it explicitly:
   ```powershell
   $env:DATABASE_URL = "sqlite:///./agentaxis.db"
   .venv\Scripts\python -m alembic upgrade head
   .venv\Scripts\python -m alembic current     # should end with (head)
   Remove-Item Env:DATABASE_URL
   ```
5. **Start** the server again and open the app.

## Recovery

**Restore the backup (exact previous state):**
```powershell
cd backend
Copy-Item agentaxis.backup-before-upgrade.db agentaxis.db -Force
```
Anything written after the backup is lost. The restored database is at the older revision, so run it with the
matching older code (for the backup taken before R1: `git checkout 143d5a2`), or upgrade it again.

**Undo the structure only:** `alembic downgrade 10ba21cede44` (with `DATABASE_URL` set as above). The removed rows
stay removed. To undo just the last step, use `alembic downgrade -1`.
