"""Workforce planner: turns a manager's goal into a list of proposed tasks.

The planner only PROPOSES a plan. It never writes to the database; the
pipeline hands the validated plan to the projects service, which saves it.

Demo AI mode (the only mode in this phase) uses KEYWORD/TEMPLATE MATCHING,
not a language model:
  1. The goal text is split into lowercase words (plus a singular form of
     plural words, e.g. "apis" -> "api").
  2. Every industry task template with no keywords is always included
     (requirements, test plan, documentation).
  3. Every template with at least one keyword found among the goal's words
     is included. Matching is whole-word, so "rapid" does not match "api".
  4. Templates that need a skill the organization doesn't define are skipped.
  5. Templates keep their YAML order, hours, priority and required skills.
The output is labelled "keyword/template matching (not a language model)"
everywhere it is shown.
"""
import re
from typing import Any, Literal, Optional

from pydantic import BaseModel, Field, field_validator

from app.ai.providers.base import AIRequest, ProviderError
from app.ai.providers.demo import demo_handler
from app.ai.service import AIResult, AIService
from app.industry.loader import TaskTemplate

PLAN_TASK = "plan_project"
MAX_TASKS = 12
DEMO_METHOD = "keyword_template"
DEMO_LABEL = "Demo planner: keyword/template matching (not a language model)"


class PlanValidationError(ValueError):
    """The proposed plan can't be used for this organization."""


class PlannedTask(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str = Field(default="", max_length=2000)
    required_skills: list[str] = Field(min_length=1, max_length=6)
    estimated_hours: float = Field(gt=0, le=80)
    priority: Literal["low", "medium", "high"] = "medium"


class ProjectPlan(BaseModel):
    """What a provider must return for the `plan_project` task."""

    tasks: list[PlannedTask] = Field(min_length=1, max_length=MAX_TASKS)
    summary: str = ""
    matched_keywords: list[str] = []  # filled by the Demo planner only

    @field_validator("tasks")
    @classmethod
    def _unique_titles(cls, tasks: list[PlannedTask]) -> list[PlannedTask]:
        titles = [t.title.strip().lower() for t in tasks]
        if len(titles) != len(set(titles)):
            raise ValueError("task titles must be unique")
        return tasks


# --------------------------------------------------------------- helpers
def goal_words(goal: str) -> set[str]:
    words = re.findall(r"[a-z0-9]+", goal.lower())
    singulars = {w[:-1] for w in words if len(w) > 3 and w.endswith("s")}
    return set(words) | singulars


def derive_title(goal: str, max_len: int = 80) -> str:
    """First sentence of the goal, trimmed at a word boundary."""
    first = re.split(r"(?<=[.!?])\s+|\n", goal.strip(), maxsplit=1)[0].strip().rstrip(".!?")
    if len(first) > max_len:
        first = first[:max_len].rsplit(" ", 1)[0].rstrip(",;:") + "…"
    return first[:1].upper() + first[1:]


def build_prompt(goal: str, title: str, skills: list[str], templates: list[dict]) -> str:
    """Prompt for a future real LLM provider. Unused while only Demo mode is enabled."""
    template_lines = "\n".join(f"- {t['title']} (skills: {', '.join(t['required_skills'])})" for t in templates)
    return (
        "You are a software project planner. Break the goal into at most "
        f"{MAX_TASKS} concrete tasks.\n"
        f"Project: {title}\nGoal: {goal}\n"
        f"Use ONLY these skills in required_skills: {', '.join(skills)}\n"
        f"Typical tasks in this industry:\n{template_lines}\n"
        "Return JSON matching the given schema."
    )


# ------------------------------------------------------ demo (rule-based)
@demo_handler(PLAN_TASK)
def demo_plan(request: AIRequest) -> dict[str, Any]:
    ctx = request.context
    words = goal_words(ctx["goal_text"])
    available = {s.lower() for s in ctx["available_skills"]}
    matched: set[str] = set()
    tasks = []
    for t in ctx["templates"]:
        keywords = [k.lower() for k in t["keywords"]]
        hits = [k for k in keywords if k in words]
        if keywords and not hits:
            continue
        if not all(s.lower() in available for s in t["required_skills"]):
            continue
        matched.update(hits)
        tasks.append({
            "title": t["title"],
            "description": t["description"],
            "required_skills": t["required_skills"],
            "estimated_hours": t["estimated_hours"],
            "priority": t["priority"],
        })
    if not tasks:
        raise ProviderError("No task templates fit this goal using the skills defined for this organization")
    keywords_text = ", ".join(sorted(matched)) or "none (generic plan)"
    return {
        "tasks": tasks,
        "summary": f"{len(tasks)} tasks selected by keyword/template matching. Matched keywords: {keywords_text}.",
        "matched_keywords": sorted(matched),
    }


# ------------------------------------------------------------ planning
def validate_plan_skills(plan: ProjectPlan, org_skills: list[str]) -> ProjectPlan:
    """Every required skill must exist in the org. Names are normalized to the org's spelling."""
    canonical = {s.lower(): s for s in org_skills}
    unknown = sorted({s for t in plan.tasks for s in t.required_skills if s.lower() not in canonical})
    if unknown:
        raise PlanValidationError(f"Plan uses skills not defined for this organization: {', '.join(unknown)}")
    for t in plan.tasks:
        t.required_skills = [canonical[s.lower()] for s in t.required_skills]
    return plan


def plan_provenance(result: AIResult) -> dict[str, Any]:
    """Who produced the plan. Derived from the provider actually used, never from model output."""
    demo = result.mode == "demo"
    return {
        "provider": result.provider,
        "mode": result.mode,
        "method": DEMO_METHOD if demo else "llm",
        "label": DEMO_LABEL if demo else f"Generated by the {result.provider} language model",
        "matched_keywords": result.data.matched_keywords if demo else [],
        "attempts": result.attempts,
        "fallback_reason": result.fallback_reason,
    }


def plan_project(
    ai: AIService,
    *,
    goal_text: str,
    title: str,
    org_skills: list[str],
    templates: list[TaskTemplate],
) -> tuple[ProjectPlan, dict[str, Any]]:
    template_dicts = [t.model_dump() for t in templates]
    request = AIRequest(
        task=PLAN_TASK,
        prompt=build_prompt(goal_text, title, org_skills, template_dicts),
        context={"goal_text": goal_text, "title": title, "available_skills": org_skills, "templates": template_dicts},
    )
    result = ai.generate(request, ProjectPlan)
    plan = validate_plan_skills(result.data, org_skills)
    return plan, plan_provenance(result)


def resolve_title(goal_text: str, title: Optional[str]) -> str:
    return title.strip() if title and title.strip() else derive_title(goal_text)
