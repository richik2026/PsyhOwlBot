from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base

WELCOME_SECONDS = 10 * 60


class User(Base):
    chat_used: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    telegram_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False, index=True)
    username: Mapped[str | None] = mapped_column(String(255), nullable=True)
    first_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    referrer_admin_id: Mapped[int | None] = mapped_column(
        ForeignKey("admins.id", ondelete="SET NULL"), nullable=True, index=True
    )
    welcome_seconds: Mapped[int] = mapped_column(Integer, default=WELCOME_SECONDS, server_default=str(WELCOME_SECONDS), nullable=False)
    gift_seconds: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0", nullable=False)
    admin_used_seconds: Mapped[int] = mapped_column(BigInteger, default=0, server_default="0", nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)



class MinuteGrant(Base):
    chat_used: Mapped[int] = mapped_column(Integer, default=0, server_default="0", nullable=False)
    __tablename__ = "minute_grants"

    request_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    actor_telegram_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    plan: Mapped[str] = mapped_column(String(20), nullable=False)
    seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime, default=datetime.utcnow, nullable=False)
