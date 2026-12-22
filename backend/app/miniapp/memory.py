"""Neon/PostgreSQL memory. All writes serialize on the authenticated user row."""
from datetime import datetime
from uuid import uuid4

from sqlalchemy import select, delete
from app.database.session import AsyncSessionLocal
from app.miniapp.access import lock_user
from app.miniapp.models import MemoryConsent, MemoryFact, VoiceTopic
from app.miniapp import topics
from app.miniapp.memory_rules import MAX_FACTS, SINGLE, clean_fact


async def settings(db, user_id):
    """Missing preference uses the product default, without recording acceptance."""
    row = await db.get(MemoryConsent, user_id, populate_existing=True)
    if row is None:
        return MemoryConsent(user_id=user_id, enabled=True, topics=True, revision=0)
    return row


async def snapshot(db, user_id):
    consent = await settings(db, user_id)
    if not consent.enabled:
        return {"enabled": False, "revision": consent.revision, "facts": []}
    rows = (await db.scalars(select(MemoryFact).where(MemoryFact.user_id == user_id)
        .order_by(MemoryFact.updated_at.desc(), MemoryFact.id).limit(MAX_FACTS))).all()
    return {"enabled": True, "topics": consent.topics, "revision": consent.revision,
            "facts": [{"id": r.id, "category": r.category, "fact": r.fact,
                       "updated_at": r.updated_at.isoformat()+"Z"} for r in rows]}


async def change_consent(db, user_id, enabled, include_topics=False):
    await lock_user(db, user_id)
    row = await db.get(MemoryConsent, user_id, populate_existing=True)
    if row is None:
        row = MemoryConsent(user_id=user_id, enabled=False, revision=0)
        db.add(row)
    row.enabled = enabled
    row.topics = enabled and include_topics
    row.revision += 1
    if not enabled:
        await db.execute(delete(VoiceTopic).where(VoiceTopic.user_id == user_id))
        await db.execute(delete(MemoryFact).where(MemoryFact.user_id == user_id))
    await db.flush()


async def edit_fact(db, user_id, fact_id, category=None, fact=None):
    """Manual update/delete invalidates all older voice session write permissions."""
    await lock_user(db, user_id)
    row = await settings(db, user_id)
    if not row.enabled:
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
    db.add(row)
    row.revision += 1
    await db.flush()
    return True


async def remember(db, user_id, revision, category, fact):
    fact = clean_fact(category, fact)
    await lock_user(db, user_id)
    consent = await settings(db, user_id)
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


async def summaries(db, user_id, limit=topics.LIMIT):
    rows = (await db.scalars(select(VoiceTopic).where(VoiceTopic.user_id == user_id)
        .order_by(VoiceTopic.updated_at.desc()).limit(limit))).all()
    return [{"topic": r.topic, "summary": r.summary, "next_step": r.next_step,
             "date": r.updated_at.isoformat()+"Z"} for r in rows]


async def topic_action(user_id, revision, call_id, action, args, *, observed_at=None):
    async with AsyncSessionLocal() as db:
        await lock_user(db, user_id)
        consent = await settings(db, user_id)
        if not consent or not consent.enabled or not consent.topics or consent.revision != revision:
            return {"saved": False}
        if action == topics.FIND:
            return {"matches": topics.search(await summaries(db, user_id), args["query"])}
        if action != topics.SAVE:
            return {"saved": False}
        if observed_at:
            last = await db.scalar(select(VoiceTopic).where(VoiceTopic.user_id == user_id,
                VoiceTopic.topic == args["topic"]).order_by(VoiceTopic.updated_at.desc()).limit(1))
            if last and (last.updated_at >= observed_at or (
                    last.summary == args["summary"] and last.next_step == args["next_step"])):
                return {"saved": False}
        key = (user_id, call_id, args["topic"])
        row = await db.get(VoiceTopic, key)
        if row is None:
            row = VoiceTopic(user_id=user_id, call_id=call_id, topic=args["topic"])
            db.add(row)
        row.summary, row.next_step = args["summary"], args["next_step"]
        row.updated_at = observed_at or datetime.utcnow()
        await db.flush()
        expired = (await db.scalars(select(VoiceTopic).where(VoiceTopic.user_id == user_id)
            .order_by(VoiceTopic.updated_at.desc()).offset(topics.LIMIT))).all()
        for old in expired:
            await db.delete(old)
        await db.commit()
        return {"saved": True}
