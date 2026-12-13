"""remove AI agents, approvals, evaluations and the planner pipeline (AgentAxis R1)

The product no longer has AI agents that own tasks, an approval step before
work starts, or automatic evaluations of people. Projects now take tasks that
people add themselves, and a manager assigns each task to a person.

  * drops ai_agents, agent_runs, approval_requests, evaluations
  * projects: goal_text -> description (renamed, keeps the text), pipeline_stage dropped
  * roles: the "evaluations.manage" permission is removed
  * tasks that an AI agent owned become unassigned (and back to "todo" unless done);
    suggestions of AI agents are deleted

Downgrade recreates the tables (empty: their rows are not restored), the
columns and the permission for roles named Admin or Manager.

Revision ID: 2a88c9ab2354
Revises: 10ba21cede44
Create Date: 2026-12-13 18:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "2a88c9ab2354"
down_revision: Union[str, Sequence[str], None] = "10ba21cede44"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

REMOVED_PERMISSION = "evaluations.manage"


def _set_role_permissions(change) -> None:
    bind = op.get_bind()
    roles = sa.table("roles", sa.column("id", sa.Integer), sa.column("name", sa.String),
                     sa.column("permissions", sa.JSON))
    for role_id, name, perms in bind.execute(sa.select(roles.c.id, roles.c.name, roles.c.permissions)).all():
        new = change(name, list(perms or []))
        if new != list(perms or []):
            bind.execute(roles.update().where(roles.c.id == role_id).values(permissions=new))


def upgrade() -> None:
    # Tasks owned by AI agents go back to the team, unassigned.
    op.execute("UPDATE tasks SET status = 'todo' WHERE assignee_type = 'agent' AND status != 'done'")
    op.execute("UPDATE tasks SET assignee_type = NULL, assignee_id = NULL WHERE assignee_type = 'agent'")
    op.execute("DELETE FROM assignment_proposals WHERE candidate_type = 'agent'")

    with op.batch_alter_table("evaluations", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_evaluations_task_id"))
        batch_op.drop_index(batch_op.f("ix_evaluations_org_id"))
    op.drop_table("evaluations")
    with op.batch_alter_table("agent_runs", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_agent_runs_task_id"))
        batch_op.drop_index(batch_op.f("ix_agent_runs_org_id"))
        batch_op.drop_index(batch_op.f("ix_agent_runs_agent_id"))
    op.drop_table("agent_runs")
    with op.batch_alter_table("approval_requests", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_approval_requests_org_id"))
    op.drop_table("approval_requests")
    with op.batch_alter_table("ai_agents", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_ai_agents_org_id"))
    op.drop_table("ai_agents")

    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.alter_column("goal_text", new_column_name="description", existing_type=sa.Text(),
                              existing_nullable=False, server_default="")
        batch_op.drop_column("pipeline_stage")

    _set_role_permissions(lambda _name, perms: [p for p in perms if p != REMOVED_PERMISSION])


def downgrade() -> None:
    _set_role_permissions(lambda name, perms: sorted(set(perms) | {REMOVED_PERMISSION})
                          if name in ("Admin", "Manager") else perms)

    with op.batch_alter_table("projects", schema=None) as batch_op:
        batch_op.add_column(sa.Column("pipeline_stage", sa.String(length=30), nullable=False,
                                      server_default="execute"))
        batch_op.alter_column("description", new_column_name="goal_text", existing_type=sa.Text(),
                              existing_nullable=False, server_default=None)
    op.execute("UPDATE projects SET pipeline_stage = 'done' WHERE status = 'completed'")

    op.create_table("ai_agents",
    sa.Column("name", sa.String(length=100), nullable=False),
    sa.Column("description", sa.Text(), nullable=False),
    sa.Column("capabilities", sa.JSON(), nullable=False),
    sa.Column("allowed_tools", sa.JSON(), nullable=False),
    sa.Column("status", sa.String(length=20), nullable=False),
    sa.Column("org_id", sa.Integer(), nullable=False),
    sa.Column("id", sa.Integer(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ),
    sa.PrimaryKeyConstraint("id")
    )
    with op.batch_alter_table("ai_agents", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_ai_agents_org_id"), ["org_id"], unique=False)

    op.create_table("approval_requests",
    sa.Column("kind", sa.String(length=30), nullable=False),
    sa.Column("ref_type", sa.String(length=30), nullable=False),
    sa.Column("ref_id", sa.Integer(), nullable=False),
    sa.Column("payload", sa.JSON(), nullable=False),
    sa.Column("status", sa.String(length=20), nullable=False),
    sa.Column("decided_by_user_id", sa.Integer(), nullable=True),
    sa.Column("org_id", sa.Integer(), nullable=False),
    sa.Column("id", sa.Integer(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["decided_by_user_id"], ["users.id"], ),
    sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ),
    sa.PrimaryKeyConstraint("id")
    )
    with op.batch_alter_table("approval_requests", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_approval_requests_org_id"), ["org_id"], unique=False)

    op.create_table("agent_runs",
    sa.Column("agent_id", sa.Integer(), nullable=False),
    sa.Column("task_id", sa.Integer(), nullable=False),
    sa.Column("status", sa.String(length=20), nullable=False),
    sa.Column("tool_calls", sa.JSON(), nullable=False),
    sa.Column("error", sa.Text(), nullable=True),
    sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
    sa.Column("org_id", sa.Integer(), nullable=False),
    sa.Column("id", sa.Integer(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["agent_id"], ["ai_agents.id"], ),
    sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ),
    sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ),
    sa.PrimaryKeyConstraint("id")
    )
    with op.batch_alter_table("agent_runs", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_agent_runs_agent_id"), ["agent_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_agent_runs_org_id"), ["org_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_agent_runs_task_id"), ["task_id"], unique=False)

    op.create_table("evaluations",
    sa.Column("task_id", sa.Integer(), nullable=False),
    sa.Column("subject_type", sa.String(length=10), nullable=False),
    sa.Column("subject_id", sa.Integer(), nullable=False),
    sa.Column("dimensions", sa.JSON(), nullable=False),
    sa.Column("overall", sa.Float(), nullable=True),
    sa.Column("overall_status", sa.String(length=30), nullable=False),
    sa.Column("summary", sa.Text(), nullable=False),
    sa.Column("inputs_snapshot", sa.JSON(), nullable=False),
    sa.Column("review_status", sa.String(length=20), nullable=False),
    sa.Column("manager_note", sa.Text(), nullable=True),
    sa.Column("reviewed_by_user_id", sa.Integer(), nullable=True),
    sa.Column("org_id", sa.Integer(), nullable=False),
    sa.Column("id", sa.Integer(), nullable=False),
    sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    sa.ForeignKeyConstraint(["org_id"], ["organizations.id"], ),
    sa.ForeignKeyConstraint(["reviewed_by_user_id"], ["users.id"], ),
    sa.ForeignKeyConstraint(["task_id"], ["tasks.id"], ),
    sa.PrimaryKeyConstraint("id")
    )
    with op.batch_alter_table("evaluations", schema=None) as batch_op:
        batch_op.create_index(batch_op.f("ix_evaluations_org_id"), ["org_id"], unique=False)
        batch_op.create_index(batch_op.f("ix_evaluations_task_id"), ["task_id"], unique=False)
