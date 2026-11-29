"""deduplicate repeated document upload requests"""
from alembic import op
import sqlalchemy as sa

revision = "0003_upload_idempotency"
down_revision = "0002_translation_history"
branch_labels = None
depends_on = None

def upgrade():
    op.add_column("documents", sa.Column("idempotency_key", sa.String(64), nullable=True))
    op.create_unique_constraint("uq_document_user_idempotency", "documents", ["user_id", "idempotency_key"])

def downgrade():
    op.drop_constraint("uq_document_user_idempotency", "documents", type_="unique")
    op.drop_column("documents", "idempotency_key")
