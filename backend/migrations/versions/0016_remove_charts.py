"""Discard retired chart settings and birth records only."""
from alembic import op

revision = "0016_remove_charts"
down_revision = "0015_chat_quota"
branch_labels = depends_on = None


def upgrade():
    op.execute("""
        UPDATE miniapp_preferences
        SET data = (data::jsonb - 'symbolic' - 'chart' - 'birth' - 'birthday_year')::text
        WHERE data::jsonb ?| ARRAY['symbolic', 'chart', 'birth', 'birthday_year']
    """)


def downgrade():
    # Deleted personal data cannot be reconstructed.
    pass
