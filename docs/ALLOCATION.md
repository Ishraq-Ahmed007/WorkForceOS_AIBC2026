# How WorkforceOS recommends who should do a task

The allocation engine ranks people and AI agents for every task in a project and
proposes the **top 3**. It is **deterministic** (same input, same output),
**normalized** (every score is between 0 and 1) and **explainable** (every
number is shown and every recommendation comes with a plain-language reason).

It uses **no AI**: it's plain arithmetic in
[`backend/app/modules/allocation/engine.py`](../backend/app/modules/allocation/engine.py).
Explanations are built from the numbers by a fixed sentence template.

**Nothing is assigned automatically.** Proposals are recommendations; a manager
must approve them first.

## The score

```
score = 0.55 × skill_match  +  0.25 × capacity_after  +  0.20 × availability
```

Each of the three parts is between 0 and 1, and the weights add up to 1.0, so the
score is always between 0 and 1. Skills matter most; capacity and availability
decide between people with similar skills.

### 1. Skill match (weight 0.55)
How well the candidate covers the task's required skills.

```
coverage(skill) = skill level ÷ 5        (0 if the candidate doesn't have the skill)
skill_match     = average coverage over all required skills
```

* People use their recorded skill levels (1–5).
* AI agents count as level **4** in every skill listed in their capabilities, and 0 in all others.

### 2. Capacity after the task (weight 0.25)
How much of the candidate's weekly capacity is left **after** taking this task.

```
load_after     = (open hours + task hours) ÷ weekly capacity hours
capacity_after = max(0, 1 − load_after)
```

* *Open hours* = estimated hours of the candidate's unfinished tasks.
* AI agents use a nominal 40-hour week.

### 3. Availability (weight 0.20)
The employee's availability, e.g. 1.0 = full time and 0.5 = half time. Active AI agents count as 1.0.

## Rules that come before the score

| Rule | Effect |
|---|---|
| Availability is 0 (e.g. on leave) | Excluded: "unavailable" |
| Person has **none** of the required skills | Excluded: "no matching skills" |
| AI agent is not active | Excluded: "agent inactive" |
| AI agent is missing **any** required capability | Excluded: "agent lacks a required capability" |
| Taking the task would push someone **over 100%** of capacity | Still eligible, but ranked **after** everyone who stays within capacity, with a warning |

The number of excluded candidates and the reasons are recorded for every task.

## Ranking, ties and workload balancing

1. Tasks are processed by priority (high → medium → low), then in plan order.
2. Candidates who stay within capacity come first. Within each group they're ranked by score.
3. **Ties** are broken by skill match, then remaining capacity, then **people before AI agents**, then name.
4. **Balancing:** after each task, the recommended candidate's open hours grow by that task's hours, so one strong person doesn't receive every task.

## What happens after the recommendations

1. The project pauses in the stage **"Awaiting manager approval"**. Every task is still unassigned.
2. A manager reviews the top 3 candidates per task and can:
   * **approve** everything as recommended,
   * **override** individual tasks (pick an alternative or anyone else in the organization) and must give a reason,
   * **reject** everything with a reason, then re-run the recommendations later.
3. Only on approval are the tasks assigned, in a single database transaction. A second click or a repeated
   request changes nothing (it gets a "409 Conflict"), and an outdated view can't be approved.
4. Every decision is written to the audit log: who decided, what was recommended, what was chosen and why.

## Fairness

The engine receives **only** skills, availability, capacity and current open work.
**Past evaluations and personal attributes are never inputs.** Tests check this.

## Worked example (seeded data, demo goal)

Goal: *"Build a customer feedback portal with login and analytics by Friday."*

**Task: "Implement user authentication"** needs *Security* and *Python*, 10 hours.

**Tomás García** (Security 5/5, Python 3/5, no open tasks, 40 h/week, 100% available):

| Part | Calculation | Value | × weight |
|---|---|---|---|
| Skill match | (5/5 + 3/5) ÷ 2 | 0.80 | × 0.55 = 0.440 |
| Capacity after | 1 − (0 + 10) ÷ 40 | 0.75 | × 0.25 = 0.1875 |
| Availability | | 1.00 | × 0.20 = 0.200 |
| **Score** | | | **0.828** |

Generated explanation:
> Recommended: Tomás García, score 0.83. Skills: Security 5/5, Python 3/5. Workload after this task: 25% of 40 h. Availability: 100%.

**Why not Priya Sharma?** Priya's skill match is equally high (Python 5/5, Security 3/5 → 0.80). But Priya already has 24 hours of open work, and earlier in the same run was recommended for "Design REST API and data model". This task would raise Priya's load to (24 + 8 + 10) ÷ 40 = 105% of the week, so Priya is ranked after everyone within capacity.

**The over-capacity rule in action**, task "Implement backend services" (Python, FastAPI, 16 h):

| Candidate | Score | Load after |
|---|---|---|
| Priya Sharma | 0.750 | 120% ⚠ |
| **Diego Martinez** (recommended) | 0.740 | 60% |

Priya's score is slightly higher, but that recommendation would overload Priya, so Diego is recommended.

**People and AI agents together:** "Write user and API documentation" goes to the **DocsWriter Agent** (0.865), because the qualified people already have more work. "Write test plan and test cases" is an exact tie between Ben Oduya and the QA Planner Agent (0.853), and Ben is recommended because ties favour people.
