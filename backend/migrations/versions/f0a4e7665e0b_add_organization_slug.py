"""add organization slug

Adds a stable `slug` identifier to organizations so the seed/reset tools can
identify demo organizations without relying on display names.

Backfill: databases seeded before this migration get slugs for the two demo
organizations (exact name match, only where slug is still empty). No rows are
deleted and no other data is changed.

Revision ID: f0a4e7665e0b
Revises: c07519022769
Create Date: 2026-11-16 17:31:44.663594

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "f0a4e7665e0b"
down_revision: Union[str, Sequence[str], None] = "c07519022769"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

BACKFILL = {
    "Nova Software Inc.": "nova-software",
    "Orbit Fintech Ltd.": "orbit-fintech",
}


def upgrade() -> None:
    # add_column + create_index are plain ALTER/CREATE INDEX statements on
    # SQLite, so the organizations table is not rebuilt.
    with op.batch_alter_table("organizations", schema=None) as batch_op:
        batch_op.add_column(sa.Column("slug", sa.String(length=60), nullable=True))
        batch_op.create_index(batch_op.f("ix_organizations_slug"), ["slug"], unique=True)

    for name, slug in BACKFILL.items():
        op.execute(
            sa.text("UPDATE organizations SET slug = :slug WHERE name = :name AND slug IS NULL")
            .bindparams(slug=slug, name=name)
        )


def downgrade() -> None:
    with op.batch_alter_table("organizations", schema=None) as batch_op:
        batch_op.drop_index(batch_op.f("ix_organizations_slug"))
        batch_op.drop_column("slug")
