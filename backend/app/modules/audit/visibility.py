"""Which audit actions belong to which area, and which are private.

The full audit log is for managers only. Employees see a short activity feed on
the dashboard; it must never reveal private evaluation or review activity about
colleagues, or managers' reasons for archiving lessons.
"""

AREAS: dict[str, tuple[str, ...]] = {
    "projects": ("project.",),
    "approvals": ("approval.", "sensitive_tool."),
    "tasks": ("task.",),
    "agents": ("agent.",),
    "evaluations": ("evaluation.",),
    "memory": ("memory.",),
    "workspace": ("workspace.", "member.", "invite.", "role.", "plan."),
    "system": ("seed.",),
}

# Never shown to employees (prefix match on the action name).
PRIVATE_PREFIXES: tuple[str, ...] = (
    "evaluation.",  # evaluations of people are private to managers and the person
    "task.reviewed",  # ratings and review comments
    "memory.lesson_archived", "memory.lesson_restored",  # managers' reasons
    "invite.", "role.", "plan.",  # workspace administration
)


def area_of(action: str) -> str:
    for area, prefixes in AREAS.items():
        if action.startswith(prefixes):
            return area
    return "other"


def visible_to_employees(action: str) -> bool:
    return not action.startswith(PRIVATE_PREFIXES)
