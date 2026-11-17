# Database migrations and recovery

WorkforceOS uses **Alembic** to change the database structure step by step. Each step ("revision") lives in
`backend/migrations/versions/`. The database records which revision it is at in the `alembic_version` table.

| Revision | What it does |
|---|---|
| `c07519022769` | Initial schema (17 tables) |
| `f0a4e7665e0b` | Organization `slug` (stable identifier for demo organizations) |
| `9bad84e2455e` | **Memory lessons:** `memory_items.project_id`, `memory_items.archived`, unique index `uq_memory_items_org_source` |

All commands below run in `backend/`. The database is chosen by `DATABASE_URL` (default: `backend/workforceos.db`).
**Always set `DATABASE_URL` explicitly** when you mean a database other than the default.

## Current status of the databases (Day 3, M8)

| Database | Revision | Note |
|---|---|---|
| `workforceos.db` (original) | `f0a4e7665e0b` | **Not migrated.** It needs the owner's separate approval. |
| `workforceos.browser-test.db` (browser testing) | `9bad84e2455e` | Migrated. Backup from before: `workforceos.browser-test.before-m8.db` |
| Temporary test databases | `9bad84e2455e` | Created fresh by every test run |

> **Important:** the current code expects revision `9bad84e2455e`. Until the original database is migrated,
> running the app directly against `workforceos.db` will fail when memory is used (for example when a task is
> accepted). The browser preview uses the migrated copy and is not affected.

## What `9bad84e2455e` changes

* Adds `project_id` (nullable, foreign key to `projects.id`, indexed) and `archived` (true/false, default false)
  to `memory_items`.
* Adds the unique index `uq_memory_items_org_source` on (`org_id`, `source_type`, `source_id`): the database
  allows only one lesson per source task per organization, also under concurrent requests.
* Additive: no rows are changed or deleted. On SQLite the `memory_items` table is rebuilt to add the foreign key;
  its rows are copied unchanged. (No other table refers to `memory_items`.)
* **Pre-check:** if duplicate (`org_id`, `source_type`, `source_id`) rows already exist, the upgrade stops before
  changing anything and lists them.

Tested on temporary databases: upgrade, data kept, downgrade, data kept, upgrade again, and refusal over duplicates
(`backend/tests/test_memory.py`).

## Procedure: migrating a database safely

Example for the original database. **Do this only with the owner's explicit approval.**

1. **Stop** anything using the database (the preview backend, `uvicorn`).
2. **Record** its current state (read-only):
   ```powershell
   Get-FileHash backend\workforceos.db
   ```
3. **Back up** the file:
   ```powershell
   Copy-Item backend\workforceos.db backend\workforceos.backup-before-9bad84e2455e.db
   ```
   (`*.db` files are git-ignored, so the backup is never committed.)
4. **Rehearse** on a copy first, and check the result:
   ```powershell
   Copy-Item backend\workforceos.db $env:TEMP\rehearsal.db
   cd backend
   $env:DATABASE_URL = "sqlite:///" + ("$env:TEMP\rehearsal.db" -replace '\\','/')
   .venv\Scripts\python -m alembic upgrade head
   Remove-Item Env:DATABASE_URL
   ```
5. **Apply** to the real file, naming it explicitly:
   ```powershell
   $env:DATABASE_URL = "sqlite:///./workforceos.db"
   .venv\Scripts\python -m alembic upgrade head
   .venv\Scripts\python -m alembic current     # should print 9bad84e2455e (head)
   Remove-Item Env:DATABASE_URL
   ```
6. **Verify:** start the app, open the Memory page, accept a test task in a copy if needed.

## Recovery

**Option 1: undo the migration (keeps all rows).**
```powershell
cd backend
$env:DATABASE_URL = "sqlite:///./workforceos.db"
.venv\Scripts\python -m alembic downgrade f0a4e7665e0b
Remove-Item Env:DATABASE_URL
```
This removes `project_id`, `archived` and the unique index. Lesson rows remain, but their project link and
archived flag are lost. Code from M8 onward then no longer matches the database; check out an earlier commit
(`git checkout 0eb8adf`) to run the app against it.

**Option 2: restore the backup (exact previous state).**
```powershell
Copy-Item backend\workforceos.backup-before-9bad84e2455e.db backend\workforceos.db -Force
```
Anything written after the backup is lost, so prefer Option 1 if the database has been used since.

**Browser-test copy:** ⚠️ *Historical, for undoing the M8 migration of the copy only.* At that time it could be
restored from `backend\workforceos.browser-test.before-m8.db`. **Don't do this today:** that backup is at the old
revision `f0a4e7665e0b`, so the current app fails on it (project creation and the Memory page). Likewise, **never copy
`workforceos.db` over the browser-test copy**. To get clean demo data, use the verified reset in
[docs/DEMO_SCRIPT.md](DEMO_SCRIPT.md#reset-to-a-clean-state). To create a test database from scratch, use the recipe
in [PROGRESS.md](../PROGRESS.md#browser-testing-never-uses-the-original-database).
