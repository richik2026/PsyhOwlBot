"""Non-expiring one-off packages. Existing balances and periods are untouched."""
from alembic import op

revision = "0012_time_packs"
down_revision = "0011_voice_topics"
branch_labels = depends_on = None


def upgrade():
    op.alter_column("paid_packages", "ends_at", nullable=True)
    op.alter_column("users", "welcome_seconds", server_default="300")


def downgrade():
    op.execute("UPDATE paid_packages SET ends_at = TIMESTAMP '9999-01-01' WHERE ends_at IS NULL")
    op.alter_column("paid_packages", "ends_at", nullable=False)
    op.alter_column("users", "welcome_seconds", server_default="1500")
