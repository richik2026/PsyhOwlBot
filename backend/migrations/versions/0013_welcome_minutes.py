"""Grant ten minutes on first registration only. Preserve all existing balances."""
from alembic import op

revision = "0013_welcome_minutes"
down_revision = "0012_time_packs"
branch_labels = depends_on = None


def upgrade():
    op.alter_column("users", "welcome_seconds", server_default="600")


def downgrade():
    op.alter_column("users", "welcome_seconds", server_default="300")
