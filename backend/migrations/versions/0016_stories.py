"""v0.0.21 (owner, 2026-12-21): short stories by band in the content catalogue — titles and
links only (D-036), read one at a time on their own sites, never twice.

Revision ID: 0016
Revises: 0015
Create Date: 2026-12-21
"""

from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None

OLD = "kind IN ('video', 'novel', 'test')"
NEW = "kind IN ('video', 'novel', 'test', 'story')"


def upgrade() -> None:
    with op.batch_alter_table("content_items") as batch:
        batch.drop_constraint("kind", type_="check")
        batch.create_check_constraint("kind", NEW)


def downgrade() -> None:
    op.execute("DELETE FROM content_items WHERE kind = 'story'")
    with op.batch_alter_table("content_items") as batch:
        batch.drop_constraint("kind", type_="check")
        batch.create_check_constraint("kind", OLD)
