"""Persistent welcome minutes, voice ledger, diary and preferences."""
from alembic import op
import sqlalchemy as sa

revision = "0008_miniapp_production"
down_revision = "0007_support_remove_admin_fk"
branch_labels = None
depends_on = None


def upgrade():
    # Earlier releases never implemented real voice accounting. Grant the
    # welcome allowance once to all current accounts as well as future ones.
    op.add_column("users", sa.Column("welcome_seconds", sa.Integer(), nullable=False, server_default="1500"))
    op.create_check_constraint("ck_users_welcome_seconds", "users", "welcome_seconds >= 0 AND welcome_seconds <= 1500")
    op.create_table("miniapp_moods",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("day", sa.Date(), primary_key=True),
        sa.Column("mood", sa.Integer(), nullable=False),
        sa.CheckConstraint("mood BETWEEN 0 AND 4", name="ck_miniapp_mood"))
    op.create_table("miniapp_voice_calls",
        sa.Column("id", sa.String(36), primary_key=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False),
        sa.Column("started_at", sa.DateTime(), nullable=False),
        sa.Column("seconds", sa.Integer(), nullable=False),
        sa.Column("lease_until", sa.DateTime(), nullable=False),
        sa.Column("ended_at", sa.DateTime(), nullable=True))
    op.create_index("ix_miniapp_voice_calls_user_id", "miniapp_voice_calls", ["user_id"])
    op.create_table("miniapp_mood_notes",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("fingerprint", sa.String(64), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column("generated_at", sa.DateTime(), nullable=False))
    op.create_table("miniapp_preferences",
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), primary_key=True),
        sa.Column("data", sa.Text(), nullable=False),
        sa.Column("last_chat_at", sa.DateTime()),
        sa.Column("last_note_at", sa.DateTime()))


def downgrade():
    op.drop_table("miniapp_preferences")
    op.drop_table("miniapp_mood_notes")
    op.drop_table("miniapp_voice_calls")
    op.drop_table("miniapp_moods")
    op.drop_constraint("ck_users_welcome_seconds", "users", type_="check")
    op.drop_column("users", "welcome_seconds")
