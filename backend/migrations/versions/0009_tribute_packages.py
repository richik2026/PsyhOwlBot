"""Separate verified Tribute payments, packages and daily usage."""
from alembic import op
import sqlalchemy as sa

revision = "0009_tribute_packages"
down_revision = "0008_miniapp_production"
branch_labels = None
depends_on = None

def upgrade():
    op.create_table("tribute_purchases",
        sa.Column("id",sa.String(64),primary_key=True),
        sa.Column("user_id",sa.Integer(),sa.ForeignKey("users.id",ondelete="CASCADE"),nullable=False),
        sa.Column("product_id",sa.BigInteger(),nullable=False),
        sa.Column("plan",sa.String(20),nullable=False),
        sa.Column("amount",sa.Numeric(10,2),nullable=False),
        sa.Column("currency",sa.String(10),nullable=False),
        sa.Column("purchased_at",sa.DateTime(),nullable=False),
        sa.Column("refunded_at",sa.DateTime()))
    op.create_index("ix_tribute_purchases_user_id","tribute_purchases",["user_id"])
    op.create_table("paid_packages",
        sa.Column("id",sa.Integer(),primary_key=True),
        sa.Column("purchase_id",sa.String(64),sa.ForeignKey("tribute_purchases.id",ondelete="CASCADE"),nullable=False),
        sa.Column("user_id",sa.Integer(),sa.ForeignKey("users.id",ondelete="CASCADE"),nullable=False),
        sa.Column("plan",sa.String(20),nullable=False),
        sa.Column("starts_at",sa.DateTime(),nullable=False),
        sa.Column("ends_at",sa.DateTime(),nullable=False),
        sa.Column("total_seconds",sa.Integer(),nullable=False),
        sa.Column("used_seconds",sa.Integer(),nullable=False,server_default="0"),
        sa.UniqueConstraint("purchase_id","starts_at",name="uq_paid_package_period"),
        sa.CheckConstraint("used_seconds >= 0 AND used_seconds <= total_seconds",name="ck_paid_package_usage"))
    op.create_index("ix_paid_packages_user_id","paid_packages",["user_id"])
    op.create_index("ix_paid_packages_purchase_id","paid_packages",["purchase_id"])
    op.create_table("voice_days",
        sa.Column("user_id",sa.Integer(),sa.ForeignKey("users.id",ondelete="CASCADE"),primary_key=True),
        sa.Column("day",sa.Date(),primary_key=True),
        sa.Column("seconds",sa.Integer(),nullable=False,server_default="0"),
        sa.CheckConstraint("seconds >= 0",name="ck_voice_day_usage"))

def downgrade():
    op.drop_table("voice_days")
    op.drop_table("paid_packages")
    op.drop_table("tribute_purchases")
