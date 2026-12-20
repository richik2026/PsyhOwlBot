"""Opt-in rolling conversation summaries."""
from alembic import op
import sqlalchemy as sa

revision = "0011_voice_topics"
down_revision = "0010_krish_memory"
branch_labels = depends_on = None


def upgrade():
    op.add_column("miniapp_memory_consent", sa.Column("topics", sa.Boolean(), nullable=False, server_default=sa.false()))
    op.create_table("miniapp_voice_topics",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("call_id", sa.String(36), primary_key=True),
        sa.Column("topic", sa.String(80), primary_key=True),
        sa.Column("summary", sa.String(400), nullable=False),
        sa.Column("next_step", sa.String(160), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False))


def downgrade():
    op.drop_table("miniapp_voice_topics")
    op.drop_column("miniapp_memory_consent", "topics")
