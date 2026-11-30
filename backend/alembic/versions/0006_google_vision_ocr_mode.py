"""persist the selected Google Vision OCR task on documents

Revision ID: 0006_google_vision_ocr_mode
Revises: 0005_password_reset
"""
from alembic import op
import sqlalchemy as sa

revision = "0006_google_vision_ocr_mode"
down_revision = "0005_password_reset"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "documents",
        sa.Column("ocr_mode", sa.String(length=20), nullable=False, server_default="document"),
    )
    op.alter_column("documents", "ocr_mode", server_default=None)


def downgrade():
    op.drop_column("documents", "ocr_mode")
