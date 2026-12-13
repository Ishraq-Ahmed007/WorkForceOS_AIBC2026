"""remove the remaining traces of AI agents

After 2a88c9ab2354 only people can own tasks, receive suggestions or write task
documents, so the columns that said "person or AI agent" are dropped, and the
records AI agents left behind are deleted:

  * task_artifacts: documents written by AI agents are deleted; produced_by_type dropped
  * audit_logs: entries made by AI agents, about AI agent runs, or assigning a
    task to an AI agent are deleted
  * memory_items: lessons learned from AI agents' work are deleted
  * tasks.assignee_type and assignment_proposals.candidate_type dropped

Downgrade adds the columns back (every row marked as a person's); the deleted
rows are not restored.

Revision ID: 6636efff6c52
Revises: 2a88c9ab2354
Create Date: 2026-12-13 21:00:00

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "6636efff6c52"
down_revision: Union[str, Sequence[str], None] = "2a88c9ab2354"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# The line every lesson from an AI agent's task had (app/modules/memory/lessons.py before R1).
AGENT_LESSON_MARK = "%**Done by:** an AI agent%"


def upgrade() -> None:
    bind = op.get_bind()

    op.execute("DELETE FROM task_artifacts WHERE produced_by_type <> 'human'")
    op.execute("DELETE FROM audit_logs WHERE actor_type = 'agent' OR action LIKE 'agent.%'")
    # "task.assigned" entries name who got the task in their details (JSON), so they are checked here.
    audit = sa.table("audit_logs", sa.column("id", sa.Integer), sa.column("action", sa.String),
                     sa.column("details", sa.JSON))
    to_agent = [row_id for row_id, details in
                bind.execute(sa.select(audit.c.id, audit.c.details).where(audit.c.action == "task.assigned")).all()
                if isinstance(details, dict) and details.get("assignee_type") == "agent"]
    if to_agent:
        bind.execute(audit.delete().where(audit.c.id.in_(to_agent)))
    memory = sa.table("memory_items", sa.column("content", sa.Text))
    bind.execute(memory.delete().where(memory.c.content.like(AGENT_LESSON_MARK)))

    with op.batch_alter_table("task_artifacts", schema=None) as batch_op:
        batch_op.drop_column("produced_by_type")
    with op.batch_alter_table("assignment_proposals", schema=None) as batch_op:
        batch_op.drop_column("candidate_type")
    with op.batch_alter_table("tasks", schema=None) as batch_op:
        batch_op.drop_column("assignee_type")


def downgrade() -> None:
    with op.batch_alter_table("tasks", schema=None) as batch_op:
        batch_op.add_column(sa.Column("assignee_type", sa.String(length=10), nullable=True))
    op.execute("UPDATE tasks SET assignee_type = 'human' WHERE assignee_id IS NOT NULL")

    with op.batch_alter_table("assignment_proposals", schema=None) as batch_op:
        batch_op.add_column(sa.Column("candidate_type", sa.String(length=10), nullable=False,
                                      server_default="human"))
    with op.batch_alter_table("task_artifacts", schema=None) as batch_op:
        batch_op.add_column(sa.Column("produced_by_type", sa.String(length=10), nullable=False,
                                      server_default="human"))
    # The original columns had no database default.
    with op.batch_alter_table("assignment_proposals", schema=None) as batch_op:
        batch_op.alter_column("candidate_type", existing_type=sa.String(length=10), server_default=None)
    with op.batch_alter_table("task_artifacts", schema=None) as batch_op:
        batch_op.alter_column("produced_by_type", existing_type=sa.String(length=10), server_default=None)
