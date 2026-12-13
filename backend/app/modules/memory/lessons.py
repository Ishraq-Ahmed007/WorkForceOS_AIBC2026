"""Build the lesson for one accepted task. Pure functions: no database, no AI.

A lesson is shared with the WHOLE workspace, so it only contains information
everyone may see:

  included: project title and description, task title, required skills, and
            an optional "lesson learned" written by the accepting reviewer.
  never:    ratings, review comments, names of people, the text of completion
            notes, secrets and contact details (everything is passed through
            the redaction filter).

In Demo AI mode the lesson is assembled by this fixed template and says so.
"""
from dataclasses import dataclass

from app.modules.memory.redaction import redact

DEMO_NOTICE = "> Assembled from accepted work by a fixed template (Demo AI mode), not written by a language model."
LEARNED_HEADING = "## Lesson learned (written by a manager)"


@dataclass(frozen=True)
class LessonInputs:
    project_title: str
    project_description: str
    task_title: str
    required_skills: list[str]
    manager_lesson: str = ""


@dataclass(frozen=True)
class BuiltLesson:
    title: str
    content: str
    redactions: int


def _first_line(text: str, limit: int = 300) -> str:
    line = next((ln.strip() for ln in text.splitlines() if ln.strip()), "")
    return line if len(line) <= limit else line[: limit - 1].rstrip() + "…"


def build_lesson(i: LessonInputs) -> BuiltLesson:
    lines = [f"# Lesson: {i.task_title}", "", DEMO_NOTICE, "",
             f"- **Project:** {i.project_title}",
             *([f"- **About the project:** {_first_line(i.project_description)}"] if i.project_description.strip() else []),
             f"- **Skills:** {', '.join(i.required_skills) or 'none recorded'}",
             "- **Done by:** a team member (accepted by a reviewer)",
             ""]
    if i.manager_lesson.strip():
        lines += [LEARNED_HEADING, i.manager_lesson.strip(), ""]
    content, count = redact("\n".join(lines).strip())
    title, title_count = redact(f"Lesson: {i.task_title}"[:200])
    return BuiltLesson(title=title, content=content, redactions=count + title_count)


def takeaways(content: str, limit: int = 3) -> list[str]:
    """The most reusable lines of a lesson: the reviewer's "lesson learned"."""
    sections: dict[str, list[str]] = {}
    current = None
    for line in content.splitlines():
        if line.startswith("## "):
            current = line
            sections[current] = []
        elif current and line.strip():
            sections[current].append(line.strip().lstrip("- ").strip())
    return sections.get(LEARNED_HEADING, [])[:limit]
