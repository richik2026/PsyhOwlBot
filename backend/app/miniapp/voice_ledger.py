"""Reserve server-owned seconds and enforce daily limits before forwarding audio."""
from datetime import datetime, timedelta
from uuid import uuid4
from fastapi import HTTPException
from sqlalchemy import select
from app.database.session import AsyncSessionLocal
from app.miniapp.access import lock_user, subscription_for, balances, packages_for, day_for
from app.miniapp.entitlements import moscow_day, seconds_until_midnight
from app.miniapp.models import VoiceCall
from app.payments.tribute.models import VoiceDay,PaidPackage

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
        sub = await subscription_for(db,user_id,True)
        packages=await packages_for(db,user_id,now)
        day=await day_for(db,user_id,now)
        quota=balances(user,sub,now,packages,day.seconds if day else 0)
        if not quota["call_available_seconds"]:
            if quota["remaining_seconds"]:
                raise HTTPException(429,"Дневной лимит исчерпан. Возвращайся завтра (МСК).")
            if quota["future_paid_seconds"]:
                raise HTTPException(429,"Минуты текущего периода закончились. Дождись следующего периода.")
            raise HTTPException(402,"Минуты разговора закончились")
        existing = await db.scalar(select(VoiceCall.id).where(VoiceCall.user_id==user_id,
            VoiceCall.ended_at.is_(None),VoiceCall.lease_until>now).limit(1))
        if existing:
            raise HTTPException(409,"Разговор уже идёт на другом устройстве")
        call_id=str(uuid4())
        db.add(VoiceCall(id=call_id,user_id=user_id,started_at=now,seconds=0,lease_until=now+timedelta(seconds=LEASE_SECONDS)))
        await db.commit()
        return call_id

async def reserve(user_id,call_id):
    async with AsyncSessionLocal() as db:
        user=await lock_user(db,user_id)
        call=await db.get(VoiceCall,call_id)
        now=datetime.utcnow()
        if not call or call.user_id!=user_id or call.ended_at or call.lease_until<=now:
            return 0,0,None,0
        sub=await subscription_for(db,user_id,True)
        packages=await packages_for(db,user_id,now)
        day=await day_for(db,user_id,now)
        quota=balances(user,sub,now,packages,day.seconds if day else 0)
        # Reserve at most one paid source per block, earliest expiry first.
        pool=[(p.ends_at,"package",p) for p in packages if p.starts_at<=now<p.ends_at and p.total_seconds>p.used_seconds]
        if sub and sub.active_until>now and sub.total_seconds>sub.used_seconds:
            pool.append((sub.active_until,"legacy",sub))
        pool.sort(key=lambda t:t[0])
        source=pool[0] if pool else None
        paid_available=min(source[2].total_seconds-source[2].used_seconds,
            max(0,int((source[0]-now).total_seconds()))) if source else 0
        limit=min(CHUNK_SECONDS,quota["call_available_seconds"],seconds_until_midnight(now))
        free,paid=allocation(quota["welcome_seconds"],paid_available,limit)
        count=free+paid
        if not count:
            reason = "daily_limit" if quota["remaining_seconds"] and (quota["daily_remaining_seconds"]==0 or seconds_until_midnight(now)==0) else "period_limit" if quota["future_paid_seconds"] else "exhausted"
            return 0,0,reason,quota["remaining_seconds"]
        user.welcome_seconds-=free
        generation=(source[1] if paid else "free",source[2].id if paid else None,moscow_day(now),source[0] if paid else None)
        if paid:
            source[2].used_seconds+=paid
        if day is None:
            day=VoiceDay(user_id=user_id,day=moscow_day(now),seconds=0)
            db.add(day)
        day.seconds+=count
        call.seconds+=count
        call.lease_until=now+timedelta(seconds=LEASE_SECONDS)
        await db.commit()
        return free,paid,generation,quota["call_available_seconds"]-count

async def finish(user_id,call_id,free=0,paid=0,generation=None):
    """Return only unused reserved seconds to their original source and day."""
    async with AsyncSessionLocal() as db:
        user=await lock_user(db,user_id)
        call=await db.get(VoiceCall,call_id)
        if not call or call.user_id!=user_id or call.ended_at:
            return
        free=min(max(0,free),1500-user.welcome_seconds)
        user.welcome_seconds+=free
        if isinstance(generation,tuple):
            kind,source_id,day_key,old_expiry=generation
            source=await db.get(PaidPackage,source_id) if kind=="package" else await subscription_for(db,user_id,True) if kind=="legacy" else None
            if source and source.user_id==user_id and (kind=="package" or source.active_until==old_expiry):
                paid=min(max(0,paid),source.used_seconds)
                source.used_seconds-=paid
            else:
                paid=0
            day=await db.get(VoiceDay,(user_id,day_key))
            if day:
                day.seconds=max(0,day.seconds-free-paid)
        else:
            paid=0
        call.seconds=max(0,call.seconds-free-paid)
        call.ended_at=datetime.utcnow()
        await db.commit()
