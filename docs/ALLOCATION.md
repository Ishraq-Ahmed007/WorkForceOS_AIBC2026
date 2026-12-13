# How AgentAxis suggests who should do a task

The matching engine ranks the people of the workspace for every unassigned task in
a project and suggests the **top 3**. It is **deterministic** (same input, same output),
**normalized** (every score is between 0 and 1) and **explainable** (every
number is shown and every recommendation comes with a plain-language reason).

It uses **no AI**: it's plain arithmetic in
[`backend/app/modules/allocation/engine.py`](../backend/app/modules/allocation/engine.py).
Explanations are built from the numbers by a fixed sentence template.

**Nothing is assigned automatically.** Suggestions are recommendations; a person
who manages projects chooses who gets each task.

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

People use their recorded skill levels (1–5).

### 2. Capacity after the task (weight 0.25)
How much of the candidate's weekly capacity is left **after** taking this task.

```
load_after     = (open hours + task hours) ÷ weekly capacity hours
capacity_after = max(0, 1 − load_after)
```

*Open hours* = estimated hours of the candidate's unfinished tasks.

### 3. Availability (weight 0.20)
The person's availability, e.g. 1.0 = full time and 0.5 = half time.

## Rules that come before the score

| Rule | Effect |
|---|---|
| Availability is 0 (e.g. on leave) | Excluded: "unavailable" |
| Person has **none** of the required skills | Excluded: "no matching skills" |
| Taking the task would push someone **over 100%** of capacity | Still eligible, but ranked **after** everyone who stays within capacity, with a warning |

The number of excluded candidates and the reasons are recorded for every task.

## Ranking, ties and workload balancing

1. Tasks are processed by priority (high → medium → low), then in the order they were added.
2. Candidates who stay within capacity come first. Within each group they're ranked by score.
3. **Ties** are broken by skill match, then remaining capacity, then name.
4. **Balancing:** after each task, the recommended candidate's open hours grow by that task's hours, so one strong person doesn't receive every task.

## When suggestions are made

* Adding a task refreshes the suggestions for **all** unassigned tasks of the project together, so the
  balancing above works across them. **Refresh suggestions** does the same, for example after workloads changed.
* A refresh replaces only the undecided suggestions of unassigned tasks. Decided ones (for tasks already
  assigned) are kept, so it stays visible who was suggested and who was chosen.
* Completed projects can't be refreshed.

## What happens next

A person with `projects.manage` clicks **Assign** next to a suggestion, or picks anyone else in the workspace
(optionally with a reason). Choosing the top suggestion is recorded as *recommended*, anyone else as an
*override*. Each run and each decision is in the audit log. Details: [TASK_WORKFLOW.md](TASK_WORKFLOW.md).

## Fairness

The engine receives **only** skills, availability, capacity and current open work.
**Review ratings and personal attributes are never inputs.** Tests check this.

## Worked example (sample workspace)

A project *"Customer feedback portal"* in the sample workspace Nova Software, with nine tasks added in this
order: requirements, REST API and data model, backend services, user authentication, user interface, frontend
screens, analytics, test plan, documentation (these are the tasks the automated tests use).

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
