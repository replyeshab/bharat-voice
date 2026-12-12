"""persist structured OCR layout for multimodal document understanding

Revision ID: 0010_document_ocr_structure
Revises: 0009_remove_news_story_cache
"""
from alembic import op
import sqlalchemy as sa

revision = "0010_document_ocr_structure"
down_revision = "0009_remove_news_story_cache"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("documents", sa.Column("ocr_structured", sa.Text(), nullable=True))


def downgrade():
    op.drop_column("documents", "ocr_structured")
