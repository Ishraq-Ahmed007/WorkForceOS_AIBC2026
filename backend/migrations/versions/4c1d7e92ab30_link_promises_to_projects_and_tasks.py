"""link promises to the project and task that deliver them

Revision ID: 4c1d7e92ab30
Revises: 1a396a16c7e6
Create Date: 2026-12-25 21:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '4c1d7e92ab30'
down_revision: Union[str, Sequence[str], None] = '1a396a16c7e6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('promisedesk_requests') as batch_op:
        batch_op.add_column(sa.Column('project_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key('fk_promisedesk_requests_project', 'projects', ['project_id'], ['id'])
    with op.batch_alter_table('promisedesk_commitments') as batch_op:
        batch_op.add_column(sa.Column('task_id', sa.Integer(), nullable=True))
        batch_op.create_foreign_key('fk_promisedesk_commitments_task', 'tasks', ['task_id'], ['id'])
        batch_op.create_index('ix_promisedesk_commitments_task_id', ['task_id'], unique=False)


def downgrade() -> None:
    with op.batch_alter_table('promisedesk_commitments') as batch_op:
        batch_op.drop_index('ix_promisedesk_commitments_task_id')
        batch_op.drop_constraint('fk_promisedesk_commitments_task', type_='foreignkey')
        batch_op.drop_column('task_id')
    with op.batch_alter_table('promisedesk_requests') as batch_op:
        batch_op.drop_constraint('fk_promisedesk_requests_project', type_='foreignkey')
        batch_op.drop_column('project_id')
