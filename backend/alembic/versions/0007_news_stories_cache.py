"""cache the AI editorial news desk result per document

Revision ID: 0007_news_stories_cache
Revises: 0006_google_vision_ocr_mode
"""
from alembic import op
import sqlalchemy as sa

revision = "0007_news_stories_cache"
down_revision = "0006_google_vision_ocr_mode"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "documents",
        sa.Column("news_stories", sa.JSON(), nullable=True),
    )


def downgrade():
    op.drop_column("documents", "news_stories")
