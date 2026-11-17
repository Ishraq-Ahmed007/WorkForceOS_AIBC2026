# AI providers: Demo AI and real models

> **Status: only Demo AI is active.** Real language-model providers are *registered* in the code but **disabled**.
> Nothing in WorkforceOS calls an external AI service, and no setting can turn that on. Enabling a real provider is a
> separate piece of work that needs the project owner's explicit approval (see [the last section](#what-enabling-a-real-provider-would-take)).

## Why it is built this way

* **The demo must work anywhere**: on a stage without Wi-Fi, with no API key, at no cost, giving the same result
  every time.
* **AI only proposes.** The project plan and the AI agents' documents go through validation before
  anything is saved. The business rules (who may approve, what an agent may do) are ordinary code and are the same in
  every mode.
* **Swapping providers changes nothing else.** All AI calls go through one interface, so a real model can be added
  later without touching projects, tasks, approvals, evaluations or memory.

## How it works

```
caller (project planner, AI agent work)
   │  AIRequest + Pydantic schema
   ▼
AIService.generate()  ── 1. ask the active provider for JSON
   │                    2. validate it against the schema
   │                    3. real providers only: retry once if invalid
   │                    4. fall back to the Demo provider, and record why
   ▼                    5. never returns unvalidated data
resolve_provider(settings) → DemoProvider (always, in this phase) + a reason
```

| File | Purpose |
|---|---|
| `backend/app/ai/providers/base.py` | The `LLMProvider` interface: `generate_json(request, schema)` |
| `backend/app/ai/providers/demo.py` | `DemoProvider`: offline, deterministic templates |
| `backend/app/ai/providers/llm.py` | `AnthropicProvider` and `OpenAICompatProvider`: registered, **refuse to run** |
| `backend/app/ai/service.py` | `resolve_provider()` picks the provider and explains why; `AIService` validates, retries and falls back; `LIVE_PROVIDERS_ENABLED = False` |

### What the Demo provider does
* **Planning:** matches keywords in the goal against task templates in `backend/app/industry/software_company.yaml`
  (for example *api, portal, login, dashboard, analytics, deploy*) and builds tasks with the required skills, hours and
  priority. Requirements, test plan and documentation tasks are always included.
* **AI agent documents:** fills a document template with the real task, project and relevant lessons from memory.
* It is **not a language model** and the UI says so with a **Demo AI mode** badge.

Allocation scores **and their explanations**, evaluations and memory search are **not AI** in any mode. They are deterministic code
([ALLOCATION.md](ALLOCATION.md), [EVALUATIONS.md](EVALUATIONS.md), [MEMORY.md](MEMORY.md)).

## Checking which provider is active

Open <http://localhost:8000/api/ai/status> while the backend runs:

```json
{"configured_provider": "demo", "active_provider": "demo", "mode": "demo", "reason": "LLM_PROVIDER is set to 'demo'"}
```

| `LLM_PROVIDER` and settings | `reason` shown |
|---|---|
| `demo` (default) | `LLM_PROVIDER is set to 'demo'` |
| `anthropic`, no key | `ANTHROPIC_API_KEY is not set` |
| `openai_compat`, something missing | for example `OPENAI_COMPAT_API_KEY, OPENAI_COMPAT_MODEL not set` |
| `anthropic` or `openai_compat`, fully configured | `real LLM integration is not enabled in this phase (requires explicit approval)` |
| anything else | `unknown LLM_PROVIDER '…'` |

In every row `active_provider` is `demo`. The response never contains keys or URLs (tested in
`backend/tests/test_ai_providers.py` and `backend/tests/test_security.py`).

## Configuration (documented, not active)

Settings are read from environment variables or from `backend\.env`. Create that file from the example; it is
git-ignored and **must never be committed**:

```powershell
cd backend
Copy-Item ..\.env.example .env
notepad .env
```

| Setting | Used by | Meaning |
|---|---|---|
| `LLM_PROVIDER` | all | `demo` (default), `anthropic` or `openai_compat` |
| `ANTHROPIC_API_KEY` | `anthropic` | API key from the Anthropic console |
| `ANTHROPIC_MODEL` | `anthropic` | Model id, default `claude-sonnet-5-5` |
| `OPENAI_COMPAT_BASE_URL` | `openai_compat` | Base URL of any OpenAI-compatible API (a hosted service or a local server) |
| `OPENAI_COMPAT_API_KEY` | `openai_compat` | Key for that API |
| `OPENAI_COMPAT_MODEL` | `openai_compat` | Model name on that API |

Restart the backend after changing `.env`. **Today, any of these settings still results in Demo AI** (last row of the
table above): the provider classes refuse to run and `LIVE_PROVIDERS_ENABLED` is `False`.

### Handling keys safely
* Keys are loaded as `SecretStr`, so they are hidden in logs, error messages and reprs.
* Keys are only read on the server; the browser never receives them, and `/api/ai/status` never returns them.
* Put keys only in `backend\.env` (git-ignored) or in environment variables, never in code, `.env.example`,
  documentation, tickets or chat.
* A secret scan runs before every commit in this project.

## What enabling a real provider would take

This is **not done** and needs the project owner's explicit approval first, because it sends data to an external,
paid service. A future milestone would:

1. **Get approval** for the provider, the model, a spending limit, and which data may be sent (task titles and goals;
   never evaluations, reviews or personal details).
2. **Implement** `generate_json` in `backend/app/ai/providers/llm.py` with the official SDK: structured JSON output
   matched to the Pydantic schema, a timeout, and no retries inside the provider (`AIService` already retries once).
3. **Turn on** `LIVE_PROVIDERS_ENABLED` in `backend/app/ai/service.py`, ideally through a setting that defaults to off.
4. **Keep the safety net:** invalid or failed output still falls back to Demo AI with a recorded reason, and every AI
   result is still validated before anything is saved. AI keeps proposing only; humans still approve.
5. **Test** with a mocked client (the test suite blocks the network on purpose), then one approved manual check with a
   small spending limit.
6. **Update the UI and docs** so the badge shows the real provider and model, and the README no longer says "demo only".

The allocation scores and evaluations would **stay deterministic** even with a real model: a model could later help word
the explanations, but it would never choose the assignee or the score.
