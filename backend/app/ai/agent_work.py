"""What an AI agent produces for a task: a text document, plus optional requested actions.

The AI only PROPOSES the document and the actions. The agent runner saves the
document and performs the actions through the permission-checked tool registry.

Demo AI mode (the only mode in this phase) builds the document from FIXED
TEMPLATES filled with the task and project details. It is not written by a
language model, and every demo document says so in its second line.
"""
from typing import Any, Literal

from pydantic import BaseModel, Field

from app.ai.providers.base import AIRequest
from app.ai.providers.demo import demo_handler
from app.ai.service import AIResult, AIService

WORK_TASK = "agent_execute_task"
DEMO_NOTICE = "> Demo AI mode: this document was produced from a fixed template, not written by a language model."
DEMO_LABEL = "Demo AI mode: fixed template (not a language model)"


class RequestedAction(BaseModel):
    """A tool call the AI would like to make. It only happens if the tool registry allows it."""

    tool: str = Field(min_length=1, max_length=60)
    args: dict[str, Any] = Field(default_factory=dict)


class WorkProduct(BaseModel):
    kind: Literal["spec", "test_plan", "doc"]
    content: str = Field(min_length=50, max_length=20_000)
    summary: str = Field(default="", max_length=500)
    requested_actions: list[RequestedAction] = Field(default_factory=list, max_length=3)


# ----------------------------------------------------- demo templates (no AI)
def _header(label: str, ctx: dict[str, Any]) -> list[str]:
    task, project, agent = ctx["task"], ctx["project"], ctx["agent"]
    return [
        f"# {label}: {task['title']}",
        "",
        DEMO_NOTICE,
        "",
        f"- **Project:** {project['title']}",
        f"- **Goal:** {project['goal_text']}",
        f"- **Prepared by:** {agent['name']} (AI agent), for human review",
        f"- **Estimated effort:** {task['estimated_hours']:g} h · **Priority:** {task['priority']}",
        "",
    ]


def _lessons(ctx: dict[str, Any]) -> list[str]:
    """Extra sections: reviewer feedback from an earlier version, and lessons from memory."""
    lines: list[str] = []
    if ctx.get("rework_feedback"):
        lines += ["## Reviewer feedback to address", *[f"- {c}" for c in ctx["rework_feedback"]], ""]
    if ctx.get("lessons"):  # from search_memory: earlier ACCEPTED work of this organization
        lines += ["## Lessons from organizational memory"]
        for m in ctx["lessons"]:
            source = f" (from '{m['source_task']}' in {m['source_project']})" if m.get("source_task") else ""
            lines.append(f"- **{m['title']}**{source}")
            lines += [f"  - {t}" for t in m.get("takeaways", [])]
        lines.append("")
    return lines


def _test_plan(ctx: dict[str, Any]) -> list[str]:
    rows = [f"| {i} | {title} | Verify the delivered result against its acceptance criteria | Works as specified |"
            for i, title in enumerate(ctx["other_tasks"], start=1)]
    n = len(rows)
    rows += [
        f"| {n + 1} | Invalid input | Submit empty, oversized and malformed values | Clear error, nothing saved |",
        f"| {n + 2} | Permissions | Try each action as a user without access | Request is refused |",
        f"| {n + 3} | Regression | Re-run the existing smoke tests | No existing feature breaks |",
    ]
    return [
        *_header("Test plan", ctx),
        "## Scope", ctx["task"]["description"] or "Test scenarios covering the acceptance criteria.", "",
        "## Test scenarios", "| # | Area | Scenario | Expected result |", "|---|---|---|---|", *rows, "",
        "## Entry criteria", "- Feature is deployed to a test environment", "- Test data is prepared", "",
        "## Exit criteria", "- All high-priority scenarios pass", "- No open critical defects", "",
        *_lessons(ctx),
        "## Open questions for the reviewer", "- Which scenarios need automation first?", "- Who signs off the results?",
    ]


def _spec(ctx: dict[str, Any]) -> list[str]:
    return [
        *_header("Technical specification", ctx),
        "## Purpose", ctx["task"]["description"] or "Define the technical design for this task.", "",
        "## Scope", *[f"- Supports: {t}" for t in ctx["other_tasks"][:6]], "",
        "## Proposed design (to be confirmed by the engineering lead)",
        "- Resources and endpoints: list each resource, its operations and its request/response fields",
        "- Data model: tables, keys and relationships, each with an owning organization",
        "- Access rules: who may read and who may change each resource",
        "- Error handling: validation errors, not-found and permission errors", "",
        *_lessons(ctx),
        "## Open questions for the reviewer", "- Expected data volumes?", "- Which fields are mandatory at launch?",
    ]


def _release_checklist(ctx: dict[str, Any]) -> list[str]:
    return [
        *_header("Release checklist", ctx),
        "## Before the release", "- [ ] All tasks of the project are reviewed and done",
        "- [ ] Tests pass on the release candidate", "- [ ] Database migrations are reviewed",
        "- [ ] Configuration and secrets are set in the target environment (never in the repository)", "",
        "## Release steps (for a human to carry out)", "1. Build the release artifact", "2. Deploy to staging",
        "3. Run the smoke tests", "4. Deploy to production", "5. Monitor errors and performance", "",
        "## Rollback plan", "- Keep the previous version ready to redeploy", "- Define who decides to roll back", "",
        *_lessons(ctx),
        "## Deployment status",
        "Nothing has been deployed. Any deployment request made by this agent waits for human approval.",
    ]


def _document(ctx: dict[str, Any]) -> list[str]:
    return [
        *_header("Working document", ctx),
        "## Summary", ctx["task"]["description"] or "Working notes for this task.", "",
        "## Audience", "- Project team", "- Reviewers and stakeholders", "",
        "## Outline", "1. Overview and goals",
        *[f"{i}. {title}" for i, title in enumerate(ctx["other_tasks"][:8], start=2)], "",
        *_lessons(ctx),
        "## Review checklist", "- [ ] Matches the project goal", "- [ ] Terms are explained", "- [ ] Owner is named",
    ]


@demo_handler(WORK_TASK)
def demo_work_product(request: AIRequest) -> dict[str, Any]:
    ctx = request.context
    skills = {s.lower() for s in ctx["task"]["required_skills"]}
    actions: list[dict[str, Any]] = []
    if skills & {"testing/qa", "test automation"}:
        kind, lines, what = "test_plan", _test_plan(ctx), "test plan"
    elif "api design" in skills:
        kind, lines, what = "spec", _spec(ctx), "technical specification"
    elif skills & {"devops", "docker", "cloud infrastructure"}:
        kind, lines, what = "doc", _release_checklist(ctx), "release checklist"
        if "request_deployment" in ctx["agent"]["allowed_tools"]:
            actions.append({"tool": "request_deployment", "args": {
                "environment": "staging",
                "reason": f"Release checklist for '{ctx['project']['title']}' is ready for a staging deployment.",
            }})
    else:
        kind, lines, what = "doc", _document(ctx), "working document"
    return {
        "kind": kind,
        "content": "\n".join(lines),
        "summary": f"Template-based {what} for '{ctx['task']['title']}'.",
        "requested_actions": actions,
    }


# ------------------------------------------------------------------ generate
def build_prompt(ctx: dict[str, Any]) -> str:
    """Prompt for a future real LLM provider. Unused while only Demo mode is enabled."""
    return (
        f"You are {ctx['agent']['name']}, an AI agent in a software company. "
        f"Write the work product for the task '{ctx['task']['title']}' "
        f"in the project '{ctx['project']['title']}' (goal: {ctx['project']['goal_text']}). "
        "Return JSON matching the schema. Write text only; you cannot run code."
    )


def provenance(result: AIResult) -> dict[str, Any]:
    """Who produced the document. Derived from the provider actually used, never from model output."""
    demo = result.mode == "demo"
    return {
        "provider": result.provider,
        "mode": result.mode,
        "method": "template" if demo else "llm",
        "label": DEMO_LABEL if demo else f"Written by the {result.provider} language model",
        "fallback_reason": result.fallback_reason,
    }


def generate_work_product(ai: AIService, context: dict[str, Any]) -> tuple[WorkProduct, dict[str, Any]]:
    result = ai.generate(AIRequest(task=WORK_TASK, prompt=build_prompt(context), context=context), WorkProduct)
    return result.data, provenance(result)
