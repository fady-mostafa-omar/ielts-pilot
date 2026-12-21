"""v0.0.20 (owner, 2026-12-21, D-051): BBC Learning English's 6 Minute English in the
listening player, beside Dalilk's two podcasts (level-up alternates them).

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-21
"""

from alembic import op

revision = "0015"
down_revision = "0014"
branch_labels = None
depends_on = None

OLD = "feed IN ('dalilk_ielts', 'dalilk_english')"
NEW = "feed IN ('dalilk_ielts', 'dalilk_english', 'bbc_6min')"


def upgrade() -> None:
    with op.batch_alter_table("podcast_episodes") as batch:
        batch.drop_constraint("feed", type_="check")
        batch.create_check_constraint("feed", NEW)


def downgrade() -> None:
    op.execute("DELETE FROM podcast_episodes WHERE feed = 'bbc_6min'")
    op.execute("DELETE FROM app_settings WHERE key = 'podcast_refreshed_bbc_6min'")
    with op.batch_alter_table("podcast_episodes") as batch:
        batch.drop_constraint("feed", type_="check")
        batch.create_check_constraint("feed", OLD)
