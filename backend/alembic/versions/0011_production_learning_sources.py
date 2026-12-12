"""add asynchronous OCR provider metadata and persistent video transcripts

Revision ID: 0011_production_learning_sources
Revises: 0010_document_ocr_structure
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0011_production_learning_sources"
down_revision = "0010_document_ocr_structure"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "documents",
        sa.Column(
            "ocr_provider",
            sa.String(length=40),
            server_default="google_vision",
            nullable=False,
        ),
    )

    op.create_table(
        "video_transcript_sessions",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("source_title", sa.String(length=255), nullable=True),
        sa.Column("source_language", sa.String(length=12), nullable=False, server_default="auto"),
        sa.Column("target_language", sa.String(length=12), nullable=False),
        sa.Column("status", sa.String(length=24), nullable=False, server_default="active"),
        sa.Column("consent_version", sa.String(length=40), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ended_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.String(length=500), nullable=True),
    )
    op.create_index(
        "ix_video_transcript_sessions_user_id",
        "video_transcript_sessions",
        ["user_id"],
    )
    op.create_index(
        "ix_video_transcript_sessions_status",
        "video_transcript_sessions",
        ["status"],
    )
    op.create_index(
        "ix_video_transcript_sessions_started_at",
        "video_transcript_sessions",
        ["started_at"],
    )
    op.create_index(
        "ix_video_transcript_user_started",
        "video_transcript_sessions",
        ["user_id", "started_at"],
    )

    op.create_table(
        "video_transcript_segments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "session_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("video_transcript_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("sequence_index", sa.Integer(), nullable=False),
        sa.Column("source_language", sa.String(length=12), nullable=False),
        sa.Column("target_language", sa.String(length=12), nullable=False),
        sa.Column("source_text", sa.Text(), nullable=False),
        sa.Column("translated_text", sa.Text(), nullable=True),
        sa.Column("audio_start_s", sa.Float(), nullable=True),
        sa.Column("audio_end_s", sa.Float(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint(
            "session_id",
            "sequence_index",
            name="uq_video_segment_session_sequence",
        ),
    )
    op.create_index(
        "ix_video_transcript_segments_session_id",
        "video_transcript_segments",
        ["session_id"],
    )
    op.create_index(
        "ix_video_transcript_segments_user_id",
        "video_transcript_segments",
        ["user_id"],
    )
    op.create_index(
        "ix_video_transcript_segments_created_at",
        "video_transcript_segments",
        ["created_at"],
    )
    op.create_index(
        "ix_video_segment_session_sequence",
        "video_transcript_segments",
        ["session_id", "sequence_index"],
    )
    op.create_index(
        "ix_video_segment_user_session",
        "video_transcript_segments",
        ["user_id", "session_id"],
    )


def downgrade():
    op.drop_index("ix_video_segment_user_session", table_name="video_transcript_segments")
    op.drop_index("ix_video_segment_session_sequence", table_name="video_transcript_segments")
    op.drop_index("ix_video_transcript_segments_created_at", table_name="video_transcript_segments")
    op.drop_index("ix_video_transcript_segments_user_id", table_name="video_transcript_segments")
    op.drop_index("ix_video_transcript_segments_session_id", table_name="video_transcript_segments")
    op.drop_table("video_transcript_segments")

    op.drop_index("ix_video_transcript_user_started", table_name="video_transcript_sessions")
    op.drop_index("ix_video_transcript_sessions_started_at", table_name="video_transcript_sessions")
    op.drop_index("ix_video_transcript_sessions_status", table_name="video_transcript_sessions")
    op.drop_index("ix_video_transcript_sessions_user_id", table_name="video_transcript_sessions")
    op.drop_table("video_transcript_sessions")
    op.drop_column("documents", "ocr_provider")
