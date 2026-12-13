# AgentAxis AI: product build plan

_Started 2026-12-13. Replaces the WorkforceOS competition demo with a real product._

## Decisions (owner, 2026-12-13)
| Topic | Decision |
|---|---|
| Hosting | One multi-workspace server (like Slack), used in a browser. Runs free on a laptop now; a cloud host later. A desktop app can wrap it later. |
| AI | Ollama on the same machine: free, private, offline. Matching and scoring stay ordinary, explainable code. If Ollama is off, the app still works (rules instead of AI). |
| Chat | An assistant chat (talk to AgentAxis) in this phase. Team channels between people come later. |
| Payments | Plans and limits now, enforced by the server. Paid plans are switched on with licence codes. A payment gateway (SSLCommerz / bKash) comes later. |
| Cost rule | Nothing that costs money: open-source libraries, local AI, local file storage. |

## How it fits together
```
Browser (Next.js) ──/api (same origin, proxied)──► FastAPI server ──► SQLite (PostgreSQL later)
                                                     ├─ identity: accounts, sessions, workspaces, roles, invites
                                                     ├─ plans: limits, usage, licence codes
                                                     ├─ modules: projects, tasks, leave, handovers, memory, data…
                                                     ├─ ai: Ollama provider, RAG index, assistant (tool calling)
                                                     └─ mcp: the same tools over the Model Context Protocol
Ollama (local) ◄── chat + embeddings
```

## Milestones
Each milestone is finished only when its tests pass, and it is committed locally.

**Progress (2026-12-13):** P1, P2 and P4 are done. The Data page arrives with P3 and the AI settings tab with P8.

| # | Milestone | What you get |
|---|---|---|
| P1 | **Accounts and workspaces** | Sign up / log in with email and password (hashed), sessions, create a workspace, switch workspaces, join with a manager's unique invite key, Discord-style roles with permissions, member management. The demo user switcher is removed. |
| P2 | **Plans and limits** | Free / Pro / Business plans, limits enforced by the server, monthly usage counters, licence codes (issued by you from a command line, redeemed by a workspace owner). |
| P3 | **Data section** | The manager sees every kind of data the workspace stores: counts, size, who can see it, a browsable table per kind, and a full export. Passwords and invite keys are never shown. |
| P4 | **Product frontend** | Login, sign up, join with a key, workspace switcher, Slack-like sidebar, Settings (workspace, members and invites, roles, plan, AI), Data page. Rebranded to AgentAxis AI. |
| P5 | **Leave, steps and files** | Leave records with dates and type; task checklists ("unfinished steps"); file uploads per task (stored on disk) with "approved" versions. |
| P6 | **Handover AI engine** | When someone goes on leave: find their affected tasks, rank backups by skills, workload during the leave, availability and experience with similar past work, build the handover pack, offer it to the best backup, who accepts (becomes the owner) or declines (the next one is asked). Manager can override. In-app notifications; a background worker handles leave start/end and expired offers. |
| P7 | **Handover UI** | Leave page, handover board, the backup's handover pack with Accept / Decline, notifications bell. |
| P8 | **Local AI and RAG** | Ollama provider (chat + embeddings), a search index of past work, files and lessons, experience matching by meaning (falls back to keywords without Ollama), AI-written handover briefs from saved facts only. |
| P9 | **Assistant** | Chat with AgentAxis: "Rafi is on sick leave until Thursday" → the assistant proposes the leave and the handovers as action cards you confirm. It acts with your permissions only. |
| P10 | **MCP server and API tokens** | The same tools over MCP (stdio and HTTP), personal API tokens tied to the member's permissions (paid plans). |
| P11 | **Hardening and docs** | Security review, browser test of the whole flow, README rewrite. |

## Default plans (placeholders, easy to change in `backend/app/modules/plans/catalog.py`)
| | Free | Pro (BDT 3,000/month) | Business |
|---|---|---|---|
| Members | 5 | 15 | 50 |
| Active projects | 2 | unlimited | unlimited |
| AI actions per month | 50 | 2,000 | 10,000 |
| Handovers per month | 3 | unlimited | unlimited |
| File storage | 1 GB | 10 GB | 50 GB |
| Custom roles | no | yes | yes |
| MCP and API tokens | no | yes | yes |
| Data export | yes | yes | yes |

## Existing features kept
Project planning, explainable recommendations, approvals, safe AI agents, task workflow and reviews, evaluations, organizational memory and the audit log all stay. They now run under real accounts and permissions instead of the demo switcher.
