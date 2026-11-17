"""memory lessons: project, uniqueness, archived

Adds to memory_items:
  * project_id  (nullable FK -> projects.id, indexed): the project of the source task
  * archived    (boolean, NOT NULL, default false): hidden from search and agents, but kept
  * uq_memory_items_org_source: UNIQUE (org_id, source_type, source_id), so the
    database itself allows only one lesson per source task per organization,
    even under concurrent requests. (Rows with source_id NULL are not affected.)

Additive: no existing data is changed or deleted. On SQLite the table is
rebuilt in "batch" mode to add the foreign key; rows are copied unchanged.

Pre-check: if duplicate (org_id, source_type, source_id) rows already exist,
the upgrade stops with a clear message instead of failing halfway.

Recovery: see docs/MIGRATIONS.md (downgrade command, or restore the backup).

Revision ID: 9bad84e2455e
Revises: f0a4e7665e0b
Create Date: 2026-11-17 20:23:54.003437

"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "9bad84e2455e"
down_revision: Union[str, Sequence[str], None] = "f0a4e7665e0b"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FK_NAME = "fk_memory_items_project_id_projects"


def upgrade() -> None:
    duplicates = op.get_bind().execute(sa.text(
        "SELECT org_id, source_type, source_id, COUNT(*) FROM memory_items "
        "WHERE source_id IS NOT NULL GROUP BY org_id, source_type, source_id HAVING COUNT(*) > 1"
    )).all()
    if duplicates:
        raise RuntimeError(
            "Cannot add the one-lesson-per-task rule: duplicate memory rows exist for "
            f"(org_id, source_type, source_id) = {[tuple(d[:3]) for d in duplicates]}. "
            "Resolve them first; nothing was changed.")

    with op.batch_alter_table("memory_items", schema=None) as batch_op:
        batch_op.add_column(sa.Column("project_id", sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column("archived", sa.Boolean(), server_default=sa.false(), nullable=False))
        batch_op.create_index(batch_op.f("ix_memory_items_project_id"), ["project_id"], unique=False)
        batch_op.create_index("uq_memory_items_org_source", ["org_id", "source_type", "source_id"], unique=True)
        batch_op.create_foreign_key(FK_NAME, "projects", ["project_id"], ["id"])


def downgrade() -> None:
    # Removes the three additions. Lesson rows themselves are kept; only their
    # project link and archived flag are lost (see docs/MIGRATIONS.md).
    with op.batch_alter_table("memory_items", schema=None) as batch_op:
        batch_op.drop_constraint(FK_NAME, type_="foreignkey")
        batch_op.drop_index("uq_memory_items_org_source")
        batch_op.drop_index(batch_op.f("ix_memory_items_project_id"))
        batch_op.drop_column("archived")
        batch_op.drop_column("project_id")
