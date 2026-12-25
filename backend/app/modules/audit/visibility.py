"""Which audit actions belong to which area, and which are private.

The full audit log is for managers only. Employees see a short activity feed on
the dashboard; it must never reveal private review activity about colleagues,
managers' reasons for archiving lessons, or workspace administration.
"""

AREAS: dict[str, tuple[str, ...]] = {
    "projects": ("project.",),
    "tasks": ("task.",),
    "memory": ("memory.",),
    "promises": ("promise.",),
    "workspace": ("workspace.", "member.", "invite.", "role.", "plan."),
    "agent": ("agent.", "card."),
    "system": ("seed.",),
}

# Never shown to employees (prefix match on the action name).
PRIVATE_PREFIXES: tuple[str, ...] = (
    "task.reviewed",  # ratings and review comments
    "memory.lesson_archived", "memory.lesson_restored",  # managers' reasons
    "invite.", "role.", "plan.",  # workspace administration
    "promise.",  # client messages and commitments: account managers only
    "agent.", "card.",  # run log and proposals: manager-only
)


def area_of(action: str) -> str:
    for area, prefixes in AREAS.items():
        if action.startswith(prefixes):
            return area
    return "other"


def visible_to_employees(action: str) -> bool:
    return not action.startswith(PRIVATE_PREFIXES)
