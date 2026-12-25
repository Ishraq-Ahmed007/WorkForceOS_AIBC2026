"""which local AI model read a client message

Revision ID: 8e5b20f4c1a7
Revises: 4c1d7e92ab30
Create Date: 2026-12-25 22:30:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = '8e5b20f4c1a7'
down_revision: Union[str, Sequence[str], None] = '4c1d7e92ab30'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    with op.batch_alter_table('promisedesk_requests') as batch_op:
        batch_op.add_column(sa.Column('ai_model', sa.String(length=80), nullable=True))


def downgrade() -> None:
    with op.batch_alter_table('promisedesk_requests') as batch_op:
        batch_op.drop_column('ai_model')
