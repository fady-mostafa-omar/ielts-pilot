"""v0.0.19: the warm-up step of a lab answer (owner, 2026-11-05/28, D-050): the writing and
speaking labs from the first day, on a ladder (A, B, C) up to the exam in full. A warm-up's
marks are approximate and never a level entry.

Revision ID: 0014
Revises: 0013
Create Date: 2026-11-28
"""

import sqlalchemy as sa
from alembic import op

revision = "0014"
down_revision = "0013"
branch_labels = None
depends_on = None


def upgrade() -> None:
    for table in ("writing_attempts", "speaking_attempts"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("step", sa.String(10), nullable=True))


def downgrade() -> None:
    for table in ("writing_attempts", "speaking_attempts"):
        with op.batch_alter_table(table) as batch:
            batch.drop_column("step")
