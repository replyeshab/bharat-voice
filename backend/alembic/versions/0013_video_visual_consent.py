"""record separate consent for sampled video-frame analysis

Revision ID: 0013_video_visual_consent
Revises: 0012_video_media_clock_offsets
"""
from alembic import op
import sqlalchemy as sa

revision = "0013_video_visual_consent"
down_revision = "0012_video_media_clock_offsets"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "video_transcript_sessions",
        sa.Column(
            "visual_consent",
            sa.Boolean(),
            server_default=sa.false(),
            nullable=False,
        ),
    )


def downgrade():
    op.drop_column("video_transcript_sessions", "visual_consent")
