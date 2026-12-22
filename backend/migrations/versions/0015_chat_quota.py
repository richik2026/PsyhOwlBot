"""Count generated replies independently from voice time."""
import sqlalchemy as sa
from alembic import op

revision = "0015_chat_quota"
down_revision = "0014_admin_minutes"
branch_labels = depends_on = None
tables = ("users", "subscriptions", "paid_packages", "minute_grants")


def upgrade():
    for table in tables:
        op.add_column(table, sa.Column("chat_used", sa.Integer(), server_default="0", nullable=False))
        op.create_check_constraint(f"ck_{table}_chat_used", table, "chat_used >= 0")
    op.create_index("ix_minute_grants_user_id", "minute_grants", ["user_id"])


def downgrade():
    op.drop_index("ix_minute_grants_user_id", table_name="minute_grants")
    for table in tables:
        op.drop_constraint(f"ck_{table}_chat_used", table, type_="check")
        op.drop_column(table, "chat_used")
