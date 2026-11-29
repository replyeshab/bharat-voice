"""remove the old BHASHINI server default from translation history

Revision ID: 0004_translation_provider_default
Revises: 0003_upload_idempotency
"""
from alembic import op
import sqlalchemy as sa

revision = "0004_translation_provider_default"
down_revision = "0003_upload_idempotency"
branch_labels = None
depends_on = None


def upgrade():
    op.alter_column(
        "translations",
        "provider",
        existing_type=sa.String(length=80),
        server_default="Unspecified",
    )


def downgrade():
    op.alter_column(
        "translations",
        "provider",
        existing_type=sa.String(length=80),
        server_default="BHASHINI",
    )
