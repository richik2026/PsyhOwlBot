"""Opt-in, per-user bounded facts; no audio or transcript columns."""
from alembic import op
import sqlalchemy as sa

revision = "0010_krish_memory"
down_revision = "0009_tribute_packages"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table("miniapp_memory_consent",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("revision", sa.Integer(), nullable=False, server_default="0"))
    op.create_table("miniapp_memory_facts",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("category", sa.String(20), nullable=False),
        sa.Column("fact", sa.String(200), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False))
    op.create_index("ix_miniapp_memory_facts_user_id", "miniapp_memory_facts", ["user_id"])


def downgrade():
    op.drop_table("miniapp_memory_facts")
    op.drop_table("miniapp_memory_consent")
