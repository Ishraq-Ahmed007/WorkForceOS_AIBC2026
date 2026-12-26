"""ChangeRelay: a client's follow-up messages and what they moved

Revision ID: a3f61c08d5e2
Revises: 8e5b20f4c1a7
Create Date: 2026-12-26 05:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = 'a3f61c08d5e2'
down_revision: Union[str, Sequence[str], None] = '8e5b20f4c1a7'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'promisedesk_changes',
        sa.Column('request_id', sa.Integer(), nullable=False),
        sa.Column('body', sa.Text(), nullable=False),
        sa.Column('status', sa.String(length=15), nullable=False),
        sa.Column('ai_model', sa.String(length=80), nullable=True),
        sa.Column('fallback_reason', sa.Text(), nullable=True),
        sa.Column('items', sa.JSON(), nullable=False),
        sa.Column('unchanged', sa.JSON(), nullable=False),
        sa.Column('decided_by_user_id', sa.Integer(), nullable=True),
        sa.Column('decided_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('org_id', sa.Integer(), nullable=False),
        sa.Column('id', sa.Integer(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(['decided_by_user_id'], ['users.id']),
        sa.ForeignKeyConstraint(['org_id'], ['organizations.id']),
        sa.ForeignKeyConstraint(['request_id'], ['promisedesk_requests.id']),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index(op.f('ix_promisedesk_changes_org_id'), 'promisedesk_changes', ['org_id'], unique=False)
    op.create_index(op.f('ix_promisedesk_changes_request_id'), 'promisedesk_changes', ['request_id'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_promisedesk_changes_request_id'), table_name='promisedesk_changes')
    op.drop_index(op.f('ix_promisedesk_changes_org_id'), table_name='promisedesk_changes')
    op.drop_table('promisedesk_changes')
