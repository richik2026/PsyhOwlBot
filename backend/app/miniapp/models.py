"""Persistent Mini App state, shared across devices."""
from datetime import date, datetime
from sqlalchemy import Date, DateTime, ForeignKey, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column
from app.database.base import Base


class MoodEntry(Base):
    __tablename__ = "miniapp_moods"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    mood: Mapped[int] = mapped_column(Integer, nullable=False)


class VoiceCall(Base):
    __tablename__ = "miniapp_voice_calls"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    started_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    seconds: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    lease_until: Mapped[datetime] = mapped_column(DateTime, nullable=False)
    ended_at: Mapped[datetime | None] = mapped_column(DateTime)


class MoodNote(Base):
    __tablename__ = "miniapp_mood_notes"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False)
    note: Mapped[str] = mapped_column(Text, nullable=False)
    generated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class MiniappPreferences(Base):
    __tablename__ = "miniapp_preferences"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    data: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    last_chat_at: Mapped[datetime | None] = mapped_column(DateTime)
    last_note_at: Mapped[datetime | None] = mapped_column(DateTime)


class MemoryConsent(Base):
    topics: Mapped[bool] = mapped_column(nullable=False, default=False)
    __tablename__ = "miniapp_memory_consent"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    enabled: Mapped[bool] = mapped_column(nullable=False, default=False)
    revision: Mapped[int] = mapped_column(Integer, nullable=False, default=0)


class MemoryFact(Base):
    __tablename__ = "miniapp_memory_facts"
    id: Mapped[str] = mapped_column(String(36), primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    category: Mapped[str] = mapped_column(String(20), nullable=False)
    fact: Mapped[str] = mapped_column(String(200), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)


class VoiceTopic(Base):
    __tablename__ = "miniapp_voice_topics"
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), primary_key=True)
    call_id: Mapped[str] = mapped_column(String(36), primary_key=True)
    topic: Mapped[str] = mapped_column(String(80), primary_key=True)
    summary: Mapped[str] = mapped_column(String(400), nullable=False)
    next_step: Mapped[str] = mapped_column(String(160), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime, nullable=False)
