# WorkforceOS

**A universal AI operating system for human–AI organizations.**
WorkforceOS coordinates human employees and AI agents: it plans projects from plain English, recommends explainable human/AI assignments, waits for manager approval, runs AI agents through permission-checked tools, produces evidence-based task evaluations for manager review, and keeps organizational memory.

This repository is the competition MVP. It demonstrates one industry package: a **software company** ("Nova Software Inc.").

> ⚠️ **Demo security only, not production authentication.** The app uses a Manager/Employee demo switcher. The backend resolves the organization from the demo user; the frontend never sends an organization ID.

## Stack
- **Frontend:** Next.js, React, TypeScript, Tailwind CSS
- **Backend:** Python 3.12, FastAPI, SQLAlchemy 2.0, Alembic
- **Database:** SQLite (the core models are portable to PostgreSQL; memory search uses SQLite FTS5 behind an interface, so a PostgreSQL search implementation would be needed)
- **AI:** provider abstraction: `demo` (offline, deterministic, the default), `anthropic`, `openai_compat`

## Setup (from a fresh clone)
_Coming soon. Will cover the backend (uv, migrations, seed) and the frontend (npm ci, dev server)._

## Demo script
_Coming soon._

## Responsible AI notes
- Evaluations are **task-specific, evidence-based recommendations** that require manager review. They are not automated employment decisions. Missing evidence is reported as `insufficient_evidence` and never guessed.
- AI agents act only through fixed, permission-checked backend tools. They never run arbitrary code. Sensitive tools require human approval.
