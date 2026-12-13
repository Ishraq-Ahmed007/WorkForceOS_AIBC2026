"""Import every model so Base.metadata is complete (used by Alembic and tests)."""
from app.modules.agents.models import AgentRun, AIAgent  # noqa: F401
from app.modules.approvals.models import ApprovalRequest  # noqa: F401
from app.modules.audit.models import AuditLog  # noqa: F401
from app.modules.employees.models import Employee, EmployeeSkill, Skill  # noqa: F401
from app.modules.evaluations.models import Evaluation  # noqa: F401
from app.modules.identity.models import Account, AuthSession  # noqa: F401
from app.modules.memory.models import MemoryItem  # noqa: F401
from app.modules.orgs.models import Department, Organization, User  # noqa: F401
from app.modules.plans.models import Licence, Subscription, UsageCounter  # noqa: F401
from app.modules.projects.models import Project  # noqa: F401
from app.modules.tasks.models import (  # noqa: F401
    AssignmentProposal,
    Task,
    TaskArtifact,
    TaskReview,
)
from app.modules.workspaces.models import Invite, MemberRole, Role  # noqa: F401
