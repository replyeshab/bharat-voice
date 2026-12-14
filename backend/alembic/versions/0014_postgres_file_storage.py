"""Add PostgreSQL-backed private file storage.

Revision ID: 0014_postgres_file_storage
Revises: 0013_video_visual_consent
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


revision = "0014_postgres_file_storage"
down_revision = "0013_video_visual_consent"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stored_files",
        sa.Column("storage_key", sa.String(length=512), primary_key=True),
        sa.Column("content", postgresql.BYTEA(), nullable=False),
        sa.Column("size_bytes", sa.BigInteger(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("stored_files")
