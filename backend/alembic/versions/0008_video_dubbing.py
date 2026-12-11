"""add asynchronous video dubbing projects

Revision ID: 0008_video_dubbing
Revises: 0007_news_stories_cache
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0008_video_dubbing"
down_revision = "0007_news_stories_cache"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "video_dubbing_projects",
        sa.Column("id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("original_filename", sa.String(length=255), nullable=False),
        sa.Column("source_storage_key", sa.String(length=512), nullable=False),
        sa.Column("dubbed_storage_key", sa.String(length=512), nullable=True),
        sa.Column("subtitle_storage_key", sa.String(length=512), nullable=True),
        sa.Column("content_type", sa.String(length=100), nullable=False),
        sa.Column("size_bytes", sa.Integer(), nullable=False),
        sa.Column("source_language", sa.String(length=12), nullable=False),
        sa.Column("target_language", sa.String(length=12), nullable=False),
        sa.Column("provider_job_id", sa.String(length=80), nullable=True),
        sa.Column("status", sa.String(length=24), server_default="queued", nullable=False),
        sa.Column("progress", sa.Integer(), server_default="0", nullable=False),
        sa.Column("current_step", sa.String(length=120), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("source_storage_key"),
        sa.UniqueConstraint("dubbed_storage_key"),
        sa.UniqueConstraint("subtitle_storage_key"),
        sa.UniqueConstraint("provider_job_id"),
    )
    op.create_index(
        op.f("ix_video_dubbing_projects_user_id"),
        "video_dubbing_projects",
        ["user_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_video_dubbing_projects_status"),
        "video_dubbing_projects",
        ["status"],
        unique=False,
    )
    op.create_index(
        op.f("ix_video_dubbing_projects_created_at"),
        "video_dubbing_projects",
        ["created_at"],
        unique=False,
    )


def downgrade():
    op.drop_index(op.f("ix_video_dubbing_projects_created_at"), table_name="video_dubbing_projects")
    op.drop_index(op.f("ix_video_dubbing_projects_status"), table_name="video_dubbing_projects")
    op.drop_index(op.f("ix_video_dubbing_projects_user_id"), table_name="video_dubbing_projects")
    op.drop_table("video_dubbing_projects")
