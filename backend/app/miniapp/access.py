from datetime import datetime
import json
from urllib.parse import parse_qsl
from sqlalchemy import select
from app.api.miniapp_admin import verified_user_id
from app.users.models import User
from app.users.service import get_or_create_user
from app.subscriptions.models import Subscription
import os

WELCOME_SECONDS = 1500

def authenticate(init_data):
    uid = verified_user_id(init_data, os.getenv("BOT_TOKEN", ""))
    info = json.loads(dict(parse_qsl(init_data))["user"])
    return uid, info

async def registered_user(session, uid, info):
    user, _ = await get_or_create_user(session, telegram_id=uid,
        username=str(info.get("username") or "")[:255] or None,
        first_name=str(info.get("first_name") or "")[:255] or None)
    return user

async def lock_user(session, uid):
    return await session.scalar(select(User).where(User.id == uid).with_for_update())

async def subscription_for(session, user_id, lock=False):
    stmt = select(Subscription).where(Subscription.user_id == user_id)
    return await session.scalar(stmt.with_for_update() if lock else stmt)

def balances(user, subscription, now=None):
    now = now or datetime.utcnow()
    active = bool(subscription and subscription.active_until > now)
    paid = max(0, subscription.total_seconds - subscription.used_seconds) if active else 0
    free = max(0, user.welcome_seconds)
    return {"has_subscription": active, "remaining_seconds": paid+free,
            "welcome_seconds": free, "paid_seconds": paid,
            "total_seconds": (subscription.total_seconds if active else 0) + WELCOME_SECONDS,
            "active_until": subscription.active_until.isoformat()+"Z" if active else None}
