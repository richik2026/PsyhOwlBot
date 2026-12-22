"""Immutable purchase identity and independently revocable time packages."""
from datetime import datetime, date
from decimal import Decimal
from sqlalchemy import BigInteger, Date, DateTime, ForeignKey, Integer, Numeric, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.database.base import Base


class TributePurchase(Base):
    __tablename__ = "tribute_purchases"
    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    product_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    plan: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[Decimal] = mapped_column(Numeric(10,2), nullable=False)
    currency: Mapped[str] = mapped_column(String(10), nullable=False)
    purchased_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    refunded_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)


class PaidPackage(Base):
    chat_used: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    __tablename__ = "paid_packages"
    __table_args__ = (UniqueConstraint("purchase_id","starts_at", name="uq_paid_package_period"),)
    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    purchase_id: Mapped[str] = mapped_column(ForeignKey("tribute_purchases.id", ondelete="CASCADE"), index=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    plan: Mapped[str] = mapped_column(String(20), nullable=False)
    starts_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    ends_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    total_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    used_seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class VoiceDay(Base):
    __tablename__ = "voice_days"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id",ondelete="CASCADE"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
