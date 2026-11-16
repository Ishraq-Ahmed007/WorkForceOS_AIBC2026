"""Allocation engine: deterministic, explainable scoring of who should do a task.

Pure functions only: no database, no AI, no randomness. Same input, same output.
Full explanation with a worked example: docs/ALLOCATION.md

SCORE (always between 0 and 1, rounded to 3 decimals)

    score = 0.55 * skill_match + 0.25 * capacity_after + 0.20 * availability

    The three weights add up to 1.0 and each component is between 0 and 1,
    so the score is normalized to 0..1.

1. skill_match (0..1): how well the candidate covers the task's required skills.
       coverage(skill) = level / 5          (level 1..5; 0 if the skill is missing)
       skill_match     = average coverage over all required skills
   Humans use their recorded skill levels. AI agents count as level 4 ("proficient")
   in each skill listed in their capabilities, and 0 in everything else.

2. capacity_after (0..1): how much weekly capacity is left AFTER taking this task.
       load_after     = (open_hours + task_hours) / weekly_capacity_hours
       capacity_after = max(0, 1 - load_after)
   open_hours = estimated hours of the candidate's unfinished tasks, plus tasks
   tentatively proposed to them earlier in the same allocation run (balancing).
   AI agents use a nominal 40 h weekly capacity.

3. availability (0..1): the employee's availability (e.g. 0.5 = half time).
   Active AI agents count as 1.0.

HARD RULES (candidate excluded, reason recorded)
   * human with availability 0                       -> "unavailable"
   * human with none of the required skills          -> "no matching skills"
   * AI agent that is not active                     -> "agent inactive"
   * AI agent missing ANY required capability        -> "agent lacks a required capability"
   Candidates over capacity stay eligible but are flagged (capacity_after = 0)
   and ranked after everyone who stays within capacity (see ORDER).

ORDER
   * Tasks are allocated by priority (high, medium, low), then in plan order.
     After each task the top candidate's open hours grow by the task's hours,
     so one strong person doesn't receive every task.
   * Candidates who would stay within capacity (load_after <= 100%) are always
     ranked before candidates who would exceed it, so nobody is recommended
     into overload while someone suitable has room.
   * Within each group: by score; ties are broken by skill_match, then
     capacity_after, then humans before agents, then name, then id.
   * The top 3 candidates per task are proposed. Nothing is assigned: a
     manager must approve.

FAIRNESS
   The engine only receives skills, availability, capacity and open work.
   Past evaluations and personal attributes are never inputs.
"""
from dataclasses import dataclass, field, replace
from typing import Literal

WEIGHTS = {"skill_match": 0.55, "capacity_after": 0.25, "availability": 0.20}
MAX_SKILL_LEVEL = 5
AGENT_SKILL_LEVEL = 4
AGENT_CAPACITY_HOURS = 40.0
TOP_N = 3
METHOD = "deterministic_scoring_v1"
PRIORITY_ORDER = {"high": 0, "medium": 1, "low": 2}

CandidateType = Literal["human", "agent"]


@dataclass(frozen=True)
class Candidate:
    """Everything the engine is allowed to know about a person or agent. Nothing else."""

    type: CandidateType
    id: int
    name: str
    skills: dict[str, int]  # lowercase skill name -> level 1..5
    availability: float  # 0..1
    capacity_hours: float
    open_hours: float
    active: bool = True


@dataclass(frozen=True)
class TaskNeed:
    id: int
    title: str
    required_skills: list[str]
    estimated_hours: float
    priority: str = "medium"


@dataclass
class Scored:
    candidate: Candidate
    score: float
    breakdown: dict
    explanation: str = ""


@dataclass
class TaskAllocation:
    task: TaskNeed
    ranked: list[Scored]  # top N, best first (may be empty)
    eligible_count: int
    excluded: dict[str, int] = field(default_factory=dict)  # reason -> count


# ----------------------------------------------------------------- scoring
def exclusion_reason(c: Candidate, task: TaskNeed) -> str | None:
    needed = [s.lower() for s in task.required_skills]
    if c.type == "agent":
        if not c.active:
            return "agent inactive"
        if any(s not in c.skills for s in needed):
            return "agent lacks a required capability"
        return None
    if c.availability <= 0:
        return "unavailable"
    if not any(s in c.skills for s in needed):
        return "no matching skills"
    return None


def score_candidate(c: Candidate, task: TaskNeed) -> Scored:
    per_skill = []
    for skill in task.required_skills:
        level = c.skills.get(skill.lower(), 0)
        per_skill.append({"skill": skill, "level": level, "coverage": round(min(level, MAX_SKILL_LEVEL) / MAX_SKILL_LEVEL, 3)})
    skill_match = sum(s["coverage"] for s in per_skill) / len(per_skill) if per_skill else 0.0

    load_after = (c.open_hours + task.estimated_hours) / c.capacity_hours if c.capacity_hours > 0 else float("inf")
    capacity_after = max(0.0, 1.0 - load_after)
    availability = min(max(c.availability, 0.0), 1.0)

    components = {"skill_match": skill_match, "capacity_after": capacity_after, "availability": availability}
    contributions = {k: WEIGHTS[k] * v for k, v in components.items()}
    score = round(sum(contributions.values()), 3)

    breakdown = {
        "method": METHOD,
        "weights": WEIGHTS,
        **{k: round(v, 3) for k, v in components.items()},
        "contributions": {k: round(v, 3) for k, v in contributions.items()},
        "skills": per_skill,
        "missing_skills": [s["skill"] for s in per_skill if s["level"] == 0],
        "open_hours_before": round(c.open_hours, 1),
        "task_hours": task.estimated_hours,
        "capacity_hours": c.capacity_hours,
        "load_after": round(load_after, 3) if load_after != float("inf") else None,
        "over_capacity": load_after > 1.0,
    }
    return Scored(candidate=c, score=score, breakdown=breakdown)


def _rank_key(s: Scored):
    b = s.breakdown
    return (1 if b["over_capacity"] else 0, -s.score, -b["skill_match"], -b["capacity_after"],
            0 if s.candidate.type == "human" else 1, s.candidate.name, s.candidate.id)


def explain(s: Scored, rank: int, best_score: float) -> str:
    """Plain-language explanation built from the breakdown by a fixed template (no AI)."""
    c, b = s.candidate, s.breakdown
    who = f"{c.name} (AI agent)" if c.type == "agent" else c.name
    head = "Recommended" if rank == 1 else f"Alternative #{rank}"
    skills = ", ".join(f"{x['skill']} {x['level']}/5" for x in b["skills"] if x["level"] > 0)
    if rank == 1:
        relation = ""
    elif s.score > best_score:
        relation = " (higher score, but ranked lower because this would exceed their weekly capacity)"
    else:
        relation = f" ({best_score - s.score:.2f} below the top candidate)"
    parts = [f"{head}: {who}, score {s.score:.2f}{relation}."]
    parts.append(f"Skills: {skills}." + (f" Missing: {', '.join(b['missing_skills'])}." if b["missing_skills"] else ""))
    if c.type == "agent":
        parts.append(f"Has every required capability (rated {AGENT_SKILL_LEVEL}/5).")
    load = f"{b['load_after'] * 100:.0f}%" if b["load_after"] is not None else "n/a"
    parts.append(f"Workload after this task: {load} of {c.capacity_hours:g} h.")
    if b["over_capacity"]:
        parts.append("Warning: this would exceed their weekly capacity.")
    parts.append(f"Availability: {b['availability'] * 100:.0f}%.")
    return " ".join(parts)


# -------------------------------------------------------------- allocation
def allocate(tasks: list[TaskNeed], candidates: list[Candidate], top_n: int = TOP_N) -> list[TaskAllocation]:
    """Rank candidates for every task, balancing tentative workload across the run."""
    pool = {(c.type, c.id): c for c in sorted(candidates, key=lambda c: (c.type, c.id))}
    ordered = sorted(enumerate(tasks), key=lambda it: (PRIORITY_ORDER.get(it[1].priority, 1), it[0]))
    results: dict[int, TaskAllocation] = {}

    for _, task in ordered:
        excluded: dict[str, int] = {}
        scored = []
        for c in pool.values():
            reason = exclusion_reason(c, task)
            if reason:
                excluded[reason] = excluded.get(reason, 0) + 1
            else:
                scored.append(score_candidate(c, task))
        scored.sort(key=_rank_key)
        top = scored[:top_n]
        for rank, s in enumerate(top, start=1):
            s.explanation = explain(s, rank, top[0].score)
        if top:  # balancing: the recommended candidate tentatively takes on this work
            best = top[0].candidate
            pool[(best.type, best.id)] = replace(best, open_hours=best.open_hours + task.estimated_hours)
        results[task.id] = TaskAllocation(task=task, ranked=top, eligible_count=len(scored),
                                          excluded=dict(sorted(excluded.items())))

    return [results[t.id] for t in tasks]  # back in plan order
