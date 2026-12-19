"""Server-owned accounting: reserve small chunks before forwarding audio."""
from datetime import datetime, timedelta
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import select
from app.database.session import AsyncSessionLocal
from app.miniapp.access import lock_user, subscription_for, balances
from app.miniapp.models import VoiceCall

CHUNK_SECONDS = 10
LEASE_SECONDS = 45

def allocation(available_free, available_paid, duration):
    free = min(max(0, available_free), duration)
    paid = min(max(0, available_paid), duration-free)
    return free, paid

async def claim(user_id):
    async with AsyncSessionLocal() as db:
        user = await lock_user(db, user_id)
        now = datetime.utcnow()
        sub = await subscription_for(db, user_id, True)
        if not balances(user, sub, now)["remaining_seconds"]:
            raise HTTPException(402, "Минуты разговора закончились")
        existing = await db.scalar(select(VoiceCall.id).where(VoiceCall.user_id == user_id,
            VoiceCall.ended_at.is_(None), VoiceCall.lease_until > now).limit(1))
        if existing:
            raise HTTPException(409, "Разговор уже идёт на другом устройстве")
        call_id = str(uuid4())
        db.add(VoiceCall(id=call_id, user_id=user_id, started_at=now,
                        seconds=0, lease_until=now+timedelta(seconds=LEASE_SECONDS)))
        await db.commit()
        return call_id

async def reserve(user_id, call_id):
    async with AsyncSessionLocal() as db:
        user = await lock_user(db, user_id)
        call = await db.get(VoiceCall, call_id)
        now = datetime.utcnow()
        if not call or call.user_id != user_id or call.ended_at or call.lease_until <= now:
            return 0, 0, None, 0
        sub = await subscription_for(db, user_id, True)
        quota = balances(user, sub, now)
        paid = quota["paid_seconds"]
        if paid:
            paid = min(paid, max(0, int((sub.active_until-now).total_seconds())))
        free, used_paid = allocation(quota["welcome_seconds"], paid, CHUNK_SECONDS)
        user.welcome_seconds -= free
        if used_paid:
            sub.used_seconds += used_paid
        call.seconds += free+used_paid
        call.lease_until = now+timedelta(seconds=LEASE_SECONDS)
        remaining = quota["remaining_seconds"]-free-used_paid
        generation = sub.active_until if used_paid else None
        await db.commit()
        return free, used_paid, generation, remaining

async def finish(user_id, call_id, free=0, paid=0, generation=None):
    """Refund unused seconds of the current reserved block on normal close."""
    async with AsyncSessionLocal() as db:
        user = await lock_user(db, user_id)
        call = await db.get(VoiceCall, call_id)
        if not call or call.user_id != user_id or call.ended_at:
            return
        free = min(free, 1500-user.welcome_seconds)
        user.welcome_seconds += free
        sub = await subscription_for(db, user_id, True)
        if paid and sub and sub.active_until == generation:
            paid = min(paid, sub.used_seconds)
            sub.used_seconds -= paid
        else:
            paid = 0
        call.seconds = max(0, call.seconds-free-paid)
        call.ended_at = datetime.utcnow()
        await db.commit()
