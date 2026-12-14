"""store small private uploads in PostgreSQL

Revision ID: 0014_postgres_stored_objects
Revises: 0013_video_visual_consent
"""
from alembic import op
import sqlalchemy as sa

revision = "0014_postgres_stored_objects"
down_revision = "0013_video_visual_consent"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "stored_objects",
        sa.Column("storage_key", sa.String(length=512), primary_key=True),
        sa.Column("content", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index(
        "ix_stored_objects_created_at",
        "stored_objects",
        ["created_at"],
        unique=False,
    )


def downgrade() -> None:
    op.drop_index("ix_stored_objects_created_at", table_name="stored_objects")
    op.drop_table("stored_objects")
