"""Track gifts separately from sales and admin usage independently of role changes."""
from alembic import op
import sqlalchemy as sa

revision = "0014_admin_minutes"
down_revision = "0013_welcome_minutes"
branch_labels = depends_on = None


def upgrade():
    for field in ("gift_seconds", "admin_used_seconds"):
        op.add_column("users", sa.Column(field, sa.BigInteger(), nullable=False, server_default="0"))
        op.create_check_constraint("ck_users_" + field, "users", field + " >= 0")
    op.create_table("minute_grants",
        sa.Column("request_id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("actor_telegram_id", sa.BigInteger(), nullable=False),
        sa.Column("plan", sa.String(20), nullable=False),
        sa.Column("seconds", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False))


def downgrade():
    op.drop_table("minute_grants")
    for field in ("gift_seconds", "admin_used_seconds"):
        op.drop_constraint("ck_users_" + field, "users", type_="check")
        op.drop_column("users", field)
