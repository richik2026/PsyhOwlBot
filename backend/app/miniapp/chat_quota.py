"""One reply per five purchased minutes. No chat content is stored."""
from datetime import datetime
from fastapi import HTTPException
from sqlalchemy import select
from app.database.session import AsyncSessionLocal
from app.miniapp.access import lock_user
from app.users.models import MinuteGrant
from app.payments.tribute.catalog import LIMITED_VOICE_PACKS
from app.payments.tribute.models import PaidPackage, TributePurchase

FREE_REPLIES = 3
SECONDS_PER_REPLY = 300


async def wallets(db, user, sub, packages, now):
    # Old subscriptions renew in place. Spend expiring credits first.
    pools = [(p.ends_at or datetime.max, p, p.total_seconds // SECONDS_PER_REPLY)
             for p in packages if p.starts_at <= now and (not p.ends_at or now < p.ends_at)]
    # packages_for omits expired voice packs. Their unused chat replies survive.
    expired = await db.scalars(select(PaidPackage)
        .join(TributePurchase, TributePurchase.id == PaidPackage.purchase_id)
        .where(PaidPackage.user_id == user.id, PaidPackage.plan.in_(LIMITED_VOICE_PACKS),
               PaidPackage.ends_at <= now, TributePurchase.refunded_at.is_(None),
               PaidPackage.chat_used * SECONDS_PER_REPLY < PaidPackage.total_seconds))
    pools.extend((datetime.max, p, p.total_seconds // SECONDS_PER_REPLY) for p in expired)
    if sub and now < sub.active_until:
        pools.append((sub.active_until, sub, sub.total_seconds // SECONDS_PER_REPLY))
    pools.append((datetime.max, user, FREE_REPLIES))
    grants = await db.scalars(select(MinuteGrant).where(MinuteGrant.user_id == user.id)
                              .order_by(MinuteGrant.created_at))
    pools.extend((datetime.max, g, g.seconds // SECONDS_PER_REPLY) for g in grants)
    return [(row, limit - row.chat_used) for _, row, limit in sorted(pools, key=lambda x: x[0])
            if row.chat_used < limit]


def remaining(pools):
    return sum(count for _, count in pools)


def reserve(pools):
    if not pools:
        raise HTTPException(402, "Ответы в чате закончились. Выбери пакет времени.")
    row = pools[0][0]
    row.chat_used += 1
    key = row.request_id if isinstance(row, MinuteGrant) else row.id
    return type(row), key, getattr(row, "active_until", None)


async def refund(user_id, ticket):
    model, key, expiry = ticket
    async with AsyncSessionLocal() as db:
        await lock_user(db, user_id)
        row = await db.get(model, key)
        if row and row.chat_used and getattr(row, "active_until", None) == expiry:
            row.chat_used -= 1
            await db.commit()
