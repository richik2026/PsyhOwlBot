"""Neon/PostgreSQL memory. All writes serialize on the authenticated user row."""
from datetime import datetime
from uuid import uuid4

from sqlalchemy import select, delete
from app.database.session import AsyncSessionLocal
from app.miniapp.access import lock_user
from app.miniapp.models import MemoryConsent, MemoryFact
from app.miniapp.memory_rules import MAX_FACTS, SINGLE, clean_fact


async def snapshot(db, user_id):
    consent = await db.get(MemoryConsent, user_id, populate_existing=True)
    if not consent or not consent.enabled:
        return {"enabled": False, "revision": consent.revision if consent else 0, "facts": []}
    rows = (await db.scalars(select(MemoryFact).where(MemoryFact.user_id == user_id)
        .order_by(MemoryFact.updated_at.desc(), MemoryFact.id).limit(MAX_FACTS))).all()
    return {"enabled": True, "revision": consent.revision,
            "facts": [{"id": r.id, "category": r.category, "fact": r.fact,
                       "updated_at": r.updated_at.isoformat()+"Z"} for r in rows]}


async def change_consent(db, user_id, enabled):
    await lock_user(db, user_id)
    row = await db.get(MemoryConsent, user_id, populate_existing=True)
    if row is None:
        row = MemoryConsent(user_id=user_id, enabled=False, revision=0)
        db.add(row)
    row.enabled = enabled
    row.revision += 1
    if not enabled:
        await db.execute(delete(MemoryFact).where(MemoryFact.user_id == user_id))
    await db.flush()


async def edit_fact(db, user_id, fact_id, category=None, fact=None):
    """Manual update/delete invalidates all older voice session write permissions."""
    await lock_user(db, user_id)
    row = await db.get(MemoryConsent, user_id, populate_existing=True)
    if not row or not row.enabled:
        return False
    entry = await db.scalar(select(MemoryFact).where(MemoryFact.user_id == user_id, MemoryFact.id == fact_id))
    if not entry:
        return False
    if fact is None:
        await db.delete(entry)
    else:
        entry.category = category
        entry.fact = clean_fact(category, fact)
        entry.updated_at = datetime.utcnow()
    row.revision += 1
    await db.flush()
    return True


async def remember(db, user_id, revision, category, fact):
    fact = clean_fact(category, fact)
    await lock_user(db, user_id)
    consent = await db.get(MemoryConsent, user_id, populate_existing=True)
    if not consent or not consent.enabled or consent.revision != revision:
        return False
    rows = (await db.scalars(select(MemoryFact).where(MemoryFact.user_id == user_id)
        .order_by(MemoryFact.updated_at.asc(), MemoryFact.id))).all()
    for row in rows:
        if row.category == category and row.fact.casefold() == fact.casefold():
            return True
    if category in SINGLE:
        for row in rows:
            if row.category == category:
                row.fact = fact
                row.updated_at = datetime.utcnow()
                return True
    if len(rows) >= MAX_FACTS:  # no silent removal of a user's memories
        return False
    db.add(MemoryFact(id=str(uuid4()), user_id=user_id, category=category, fact=fact,
                      updated_at=datetime.utcnow()))
    return True


async def remember_from_voice(user_id, revision, category, fact):
    async with AsyncSessionLocal() as db:
        ok = await remember(db, user_id, revision, category, fact)
        await db.commit()
        return ok
