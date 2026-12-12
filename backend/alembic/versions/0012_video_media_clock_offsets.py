"""store estimated media-clock offsets for live transcript segments

Revision ID: 0012_video_media_clock_offsets
Revises: 0011_production_learning_sources
"""
from alembic import op
import sqlalchemy as sa

revision = "0012_video_media_clock_offsets"
down_revision = "0011_production_learning_sources"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "video_transcript_segments",
        sa.Column("video_start_s", sa.Float(), nullable=True),
    )
    op.add_column(
        "video_transcript_segments",
        sa.Column("video_end_s", sa.Float(), nullable=True),
    )
    op.add_column(
        "video_transcript_segments",
        sa.Column("video_time_mapping", sa.String(length=24), nullable=True),
    )


def downgrade():
    op.drop_column("video_transcript_segments", "video_time_mapping")
    op.drop_column("video_transcript_segments", "video_end_s")
    op.drop_column("video_transcript_segments", "video_start_s")
