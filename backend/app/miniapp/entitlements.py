"""One authoritative balance for legacy access, purchases, and gift time."""
from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo
from sqlalchemy import select
from app.payments.tribute.models import PaidPackage, TributePurchase, VoiceDay
from app.payments.tribute.catalog import PLANS

WELCOME_SECONDS = 300

MOSCOW = ZoneInfo("Europe/Moscow")

def moscow_day(now):
    return now.replace(tzinfo=timezone.utc).astimezone(MOSCOW).date()

def can_upgrade(packages, now):
    # Only advertise the add-on for 48 hours after the latest one-hour payment.
    last = max((p.starts_at for p in packages if p.plan=="hour1"), default=None)
    return bool(last and last <= now < last + timedelta(hours=48)
                and not any(p.plan=="extra3" and p.starts_at>=last for p in packages))


async def packages_for(session, user_id, now=None):
    now = now or datetime.utcnow()
    # Includes future periods of a current purchase, so Premium has an expiry of 90 days.
    return list((await session.scalars(select(PaidPackage)
        .join(TributePurchase,TributePurchase.id==PaidPackage.purchase_id)
        .where(PaidPackage.user_id==user_id, (PaidPackage.ends_at.is_(None) | (PaidPackage.ends_at>now)),
               TributePurchase.refunded_at.is_(None))
        .order_by(PaidPackage.ends_at,PaidPackage.id))).all())

async def day_for(session,user_id,now=None):
    return await session.get(VoiceDay,(user_id,moscow_day(now or datetime.utcnow())))

def balances(user, subscription, now=None, packages=(), day_used=0):
    now = now or datetime.utcnow()
    legacy = bool(subscription and subscription.active_until>now)
    active_packages = [p for p in packages if p.starts_at<=now and (p.ends_at is None or now<p.ends_at)]
    future = [p for p in packages if p.starts_at>now]
    sources = ([subscription] if legacy else []) + active_packages
    total_paid = sum(max(0,p.total_seconds) for p in sources)
    used_paid = sum(max(0,min(p.used_seconds,p.total_seconds)) for p in sources)
    paid = max(0,total_paid-used_paid)
    free = max(0,user.welcome_seconds)
    end_dates = ([subscription.active_until] if legacy else [])+[p.ends_at for p in packages if p.ends_at]
    plan_codes = set(p.plan for p in active_packages if p.ends_at or p.used_seconds<p.total_seconds) | ({"plus"} if legacy else set())
    permanent = sum(max(0,p.total_seconds-p.used_seconds) for p in active_packages if p.ends_at is None)
    remain=paid+free
    plan_name = " + ".join(PLANS[k].name for k in PLANS if k in plan_codes)
    return {"has_subscription":bool(plan_codes or future),"remaining_seconds":remain,
        "welcome_seconds":free,"paid_seconds":paid,"paid_total_seconds":total_paid,"paid_used_seconds":used_paid,
        "total_seconds":total_paid+max(free,WELCOME_SECONDS),
        "permanent_seconds":permanent,
        "active_until":max(end_dates).isoformat()+"Z" if end_dates and not permanent else None,
        "call_available_seconds":remain,
        "daily_remaining_seconds":None,"daily_limit_seconds":None,
        "future_paid_seconds":sum(p.total_seconds for p in future),
        "next_period_at":min(p.starts_at for p in future).isoformat()+"Z" if future else None,
        "plan_name":plan_name or None}
