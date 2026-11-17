"""Task-specific, evidence-based evaluation. Pure functions: no database, no AI, no randomness.

An evaluation covers ONE accepted task, never a person as a whole. It is a
RECOMMENDATION that a manager must review, not an employment decision.

Each dimension is scored from recorded evidence, or marked "insufficient_evidence".
Nothing is guessed.

  quality      rating the reviewer gave the accepted work:  rating / 5
  timeliness   accepted on or before the due date: 1.0; each day late costs 0.2 (not below 0)
               (needs a due date; raw speed is never rewarded)
  rework       times the work was sent back before acceptance: 0 -> 1.0, 1 -> 0.7, 2 -> 0.4, 3+ -> 0.2
  reliability  AI agents only: share of the agent's runs on this task that did not fail

NEVER used: output length, speed, hours logged, lines of code, personal attributes.
Estimated hours and priority are shown as context only.

Overall = weighted average of the dimensions that have evidence (weights
re-scaled to those dimensions). With fewer than 2 such dimensions the result
is "insufficient_evidence" and there is NO overall score.
"""
import math
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Optional

METHOD = "evidence_rules_v1"
METHOD_LABEL = "Calculated by fixed rules from recorded evidence (no AI)"
DISCLAIMER = "Recommendation only. Not an automated employment decision. A manager must review it."
MIN_DIMENSIONS = 2
WEIGHTS = {
    "human": {"quality": 0.5, "timeliness": 0.25, "rework": 0.25},
    "agent": {"quality": 0.4, "timeliness": 0.2, "rework": 0.2, "reliability": 0.2},
}
REWORK_SCORES = {0: 1.0, 1: 0.7, 2: 0.4}
LATE_PENALTY_PER_DAY = 0.2


@dataclass(frozen=True)
class EvidenceInputs:
    """Everything the engine may know. Nothing about output length, speed or the person."""

    subject_type: str  # human | agent
    task_title: str
    subject_name: str
    accepted_rating: Optional[int]  # rating of the review that accepted the work
    review_count: int
    rework_count: int
    due_date: Optional[datetime]
    completed_at: Optional[datetime]
    runs_ok: int = 0  # agents: runs that finished
    runs_failed: int = 0  # agents: runs that failed
    estimated_hours: Optional[float] = None  # context only
    priority: Optional[str] = None  # context only


def _dim(score: Optional[float], evidence: list[str], weight: float) -> dict[str, Any]:
    return {"score": None if score is None else round(score, 2),
            "status": "insufficient_evidence" if score is None else "scored",
            "evidence": evidence, "weight": weight}


def _quality(i: EvidenceInputs, w: float) -> dict:
    if i.accepted_rating is None:
        return _dim(None, ["No reviewer rating is recorded for the accepted work."], w)
    return _dim(i.accepted_rating / 5, [f"The reviewer rated the accepted work {i.accepted_rating}/5."], w)


def _timeliness(i: EvidenceInputs, w: float) -> dict:
    if i.due_date is None or i.completed_at is None:
        return _dim(None, ["No due date is recorded, so timeliness can't be judged."], w)
    due, done = i.due_date.replace(tzinfo=None), i.completed_at.replace(tzinfo=None)
    if done <= due:
        return _dim(1.0, [f"Accepted on {done:%Y-%m-%d}, on or before the due date {due:%Y-%m-%d}."], w)
    days = math.ceil((done - due).total_seconds() / 86400)
    return _dim(max(0.0, 1 - LATE_PENALTY_PER_DAY * days),
                [f"Accepted on {done:%Y-%m-%d}, {days} day{'s' if days != 1 else ''} after the due date {due:%Y-%m-%d}."], w)


def _rework(i: EvidenceInputs, w: float) -> dict:
    if i.review_count == 0:
        return _dim(None, ["The work was never reviewed, so there is no rework record."], w)
    n = i.rework_count
    text = "Accepted without being sent back." if n == 0 else f"Sent back {n} time{'s' if n != 1 else ''} before acceptance."
    return _dim(REWORK_SCORES.get(n, 0.2), [text], w)


def _reliability(i: EvidenceInputs, w: float) -> dict:
    total = i.runs_ok + i.runs_failed
    if total == 0:
        return _dim(None, ["No agent runs are recorded for this task."], w)
    return _dim(i.runs_ok / total, [f"{i.runs_ok} of {total} agent run{'s' if total != 1 else ''} on this task finished without failing."], w)


def evaluate(i: EvidenceInputs) -> dict[str, Any]:
    weights = WEIGHTS["agent" if i.subject_type == "agent" else "human"]
    dimensions = {"quality": _quality(i, weights["quality"]), "timeliness": _timeliness(i, weights["timeliness"]),
                  "rework": _rework(i, weights["rework"])}
    if i.subject_type == "agent":
        dimensions["reliability"] = _reliability(i, weights["reliability"])

    scored = {k: d for k, d in dimensions.items() if d["status"] == "scored"}
    who = f"{i.subject_name} (AI agent)" if i.subject_type == "agent" else i.subject_name
    if len(scored) < MIN_DIMENSIONS:
        overall, status = None, "insufficient_evidence"
        summary = (f"Insufficient evidence to evaluate '{i.task_title}' for {who}: only {len(scored)} of "
                   f"{len(dimensions)} dimensions have evidence, so no overall score was produced.")
    else:
        total_weight = sum(d["weight"] for d in scored.values())
        overall = round(sum(d["score"] * d["weight"] for d in scored.values()) / total_weight, 2)
        status = "scored"
        missing = [k for k in dimensions if k not in scored]
        summary = (f"Task-specific evaluation of '{i.task_title}' for {who}: {overall:.0%} overall, from "
                   f"{len(scored)} of {len(dimensions)} dimensions with evidence"
                   + (f" (no evidence for: {', '.join(missing)})." if missing else "."))
    return {"dimensions": dimensions, "overall": overall, "overall_status": status, "summary": summary}
