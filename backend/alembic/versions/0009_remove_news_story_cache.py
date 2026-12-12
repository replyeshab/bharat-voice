"""remove the unused newspaper editorial cache

Revision ID: 0009_remove_news_story_cache
Revises: 0008_video_dubbing
"""
from alembic import op
import sqlalchemy as sa

revision = "0009_remove_news_story_cache"
down_revision = "0008_video_dubbing"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_column("documents", "news_stories")


def downgrade():
    op.add_column(
        "documents",
        sa.Column("news_stories", sa.JSON(), nullable=True),
    )
