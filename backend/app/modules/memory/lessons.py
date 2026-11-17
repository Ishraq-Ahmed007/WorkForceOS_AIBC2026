"""Build the lesson for one accepted task. Pure functions: no database, no AI.

A lesson is shared with the WHOLE organization and with AI agents, so it only
contains information everyone may see:

  included: project title and goal, task title, required skills, what was
            delivered (document titles and section headings), feedback on an
            AI AGENT's work (agent reviews are open), and an optional
            "lesson learned" written by the accepting manager.
  never:    ratings, evaluations, review comments on a PERSON's work, names of
            people, the text of completion notes, secrets and contact details
            (everything is passed through the redaction filter).

In Demo AI mode the lesson is assembled by this fixed template and says so.
"""
import re
from dataclasses import dataclass, field

from app.modules.memory.redaction import redact

DEMO_NOTICE = "> Assembled from accepted work by a fixed template (Demo AI mode), not written by a language model."
LEARNED_HEADING = "## Lesson learned (written by a manager)"
FEEDBACK_HEADING = "## Feedback that improved the work"
DELIVERED_HEADING = "## What was delivered"
MAX_HEADINGS_PER_DOC = 8


@dataclass(frozen=True)
class DeliveredDoc:
    title: str
    kind: str
    content: str  # used only to extract section headings (never stored in full)


@dataclass(frozen=True)
class LessonInputs:
    project_title: str
    goal_text: str
    task_title: str
    required_skills: list[str]
    assignee_type: str  # human | agent
    documents: list[DeliveredDoc] = field(default_factory=list)
    agent_feedback: list[str] = field(default_factory=list)  # rework comments on an AI agent's work
    manager_lesson: str = ""


@dataclass(frozen=True)
class BuiltLesson:
    title: str
    content: str
    redactions: int


def _headings(content: str) -> list[str]:
    return [m.strip() for m in re.findall(r"^##\s+(.+)$", content, flags=re.MULTILINE)][:MAX_HEADINGS_PER_DOC]


def build_lesson(i: LessonInputs) -> BuiltLesson:
    lines = [f"# Lesson: {i.task_title}", "", DEMO_NOTICE, "",
             f"- **Project:** {i.project_title}",
             f"- **Goal:** {i.goal_text}",
             f"- **Skills:** {', '.join(i.required_skills) or 'none recorded'}",
             f"- **Done by:** {'an AI agent' if i.assignee_type == 'agent' else 'a team member'} (accepted by a manager)",
             ""]
    if i.manager_lesson.strip():
        lines += [LEARNED_HEADING, i.manager_lesson.strip(), ""]
    feedback = [f.strip() for f in i.agent_feedback if f and f.strip()]
    if i.assignee_type == "agent" and feedback:
        lines += [FEEDBACK_HEADING, *[f"- {f}" for f in feedback], ""]
    docs = [d for d in i.documents if d.kind != "note"]  # completion notes may mention people: not copied
    if docs:
        lines += [DELIVERED_HEADING]
        for d in docs:
            heads = _headings(d.content)
            lines.append(f"- {d.title}" + (f" (sections: {', '.join(heads)})" if heads else ""))
        lines.append("")
    content, count = redact("\n".join(lines).strip())
    title, title_count = redact(f"Lesson: {i.task_title}"[:200])
    return BuiltLesson(title=title, content=content, redactions=count + title_count)


def takeaways(content: str, limit: int = 3) -> list[str]:
    """The most reusable lines of a lesson: the manager's lesson, then feedback, then deliverables."""
    sections: dict[str, list[str]] = {}
    current = None
    for line in content.splitlines():
        if line.startswith("## "):
            current = line
            sections[current] = []
        elif current and line.strip():
            sections[current].append(line.strip().lstrip("- ").strip())
    out = sections.get(LEARNED_HEADING, []) + sections.get(FEEDBACK_HEADING, []) + sections.get(DELIVERED_HEADING, [])
    return out[:limit]
