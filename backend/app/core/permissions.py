"""Workspace permissions (Discord-style: roles bundle permissions; a member's
permissions are the union of their roles' permissions).

* The workspace OWNER always has every permission and can't be removed.
* Every member, whatever their roles, can: see the workspace, its people and
  projects, work on their own tasks and record their own leave. Everything else needs a permission below.
* Nobody can hand out a permission they don't hold themselves (only the owner
  can grant anything), so roles can't be used to escalate privileges.
"""

WORKSPACE_MANAGE = "workspace.manage"
BILLING_MANAGE = "billing.manage"
MEMBERS_INVITE = "members.invite"
MEMBERS_MANAGE = "members.manage"
ROLES_MANAGE = "roles.manage"
DATA_VIEW = "data.view"
AUDIT_VIEW = "audit.view"
PROJECTS_MANAGE = "projects.manage"
TASKS_REVIEW = "tasks.review"
MEMORY_MANAGE = "memory.manage"
LEAVE_MANAGE = "leave.manage"
CLIENTS_MANAGE = "clients.manage"
PROMISES_MANAGE = "promises.manage"

# name -> plain-language description (shown in the Roles settings page)
CATALOG: dict[str, str] = {
    WORKSPACE_MANAGE: "Change the workspace name and settings (including AI settings)",
    BILLING_MANAGE: "Change the plan and redeem licence codes",
    MEMBERS_INVITE: "Create and revoke invite keys",
    MEMBERS_MANAGE: "Remove members, change their roles and edit their work profiles",
    ROLES_MANAGE: "Create, edit and delete roles",
    DATA_VIEW: "See the Data section and export the workspace's data",
    AUDIT_VIEW: "Read the audit log",
    PROJECTS_MANAGE: "Create projects and tasks, and assign people to them",
    TASKS_REVIEW: "Review other people's work and act on tasks on their behalf",
    MEMORY_MANAGE: "Save, archive and restore organizational lessons",
    LEAVE_MANAGE: "Record anyone's leave and manage handovers",
    CLIENTS_MANAGE: "Add clients, read their messages and sync the connected inbox",
    PROMISES_MANAGE: "Read promises, confirm commitments and record agreed dates",
}
ALL: frozenset[str] = frozenset(CATALOG)

# Roles every new workspace starts with. "Member" is given to people who join.
DEFAULT_ROLES: list[dict] = [
    {"name": "Admin", "color": "#b91c1c", "permissions": sorted(ALL - {BILLING_MANAGE}), "is_default": False},
    {"name": "Manager", "color": "#1d4ed8", "permissions": sorted({
        PROJECTS_MANAGE, TASKS_REVIEW, MEMORY_MANAGE, LEAVE_MANAGE,
        CLIENTS_MANAGE, PROMISES_MANAGE, AUDIT_VIEW, MEMBERS_INVITE, DATA_VIEW}), "is_default": False},
    {"name": "Member", "color": "#475569", "permissions": [], "is_default": True},
]


def validate(perms: list[str]) -> list[str]:
    """Known permission names only, de-duplicated and sorted. Raises ValueError otherwise."""
    unknown = sorted(set(perms) - ALL)
    if unknown:
        raise ValueError(f"Unknown permission(s): {', '.join(unknown)}")
    return sorted(set(perms))
