"""One authoritative balance for legacy access, purchases, and gift time."""
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from sqlalchemy import select
from app.payments.tribute.models import PaidPackage, TributePurchase, VoiceDay
from app.payments.tribute.catalog import PLANS, LIMITED_VOICE_PACKS
from app.users.models import WELCOME_SECONDS
from app.admins.models import Admin
from app.admins.service import MAIN_ADMIN_TELEGRAM_ID

# Rolling compatibility value for numeric clients. Admin usage never drains it.
ADMIN_SECONDS = 222_222 * 60


async def active_admin_ids(session, telegram_ids):
    result = await session.scalars(select(Admin.telegram_id).where(
        Admin.telegram_id.in_(telegram_ids), Admin.is_active.is_(True),
        Admin.role.in_(("ADMIN", "SUPER_ADMIN"))))
    return set(result) | {MAIN_ADMIN_TELEGRAM_ID}


async def admin_access(session, user):
    return user.telegram_id in await active_admin_ids(session, [user.telegram_id])



MOSCOW = ZoneInfo("Europe/Moscow")

def moscow_day(now):
    return now.replace(tzinfo=timezone.utc).astimezone(MOSCOW).date()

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

def balances(user, subscription, now=None, packages=(), day_used=0, *, is_admin=False):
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
    expiring = [p for p in active_packages if p.ends_at and p.plan in LIMITED_VOICE_PACKS
                and p.used_seconds < p.total_seconds]
    deadline = min((p.ends_at for p in expiring), default=None)
    permanent = sum(max(0,p.total_seconds-p.used_seconds) for p in active_packages if p.ends_at is None)
    gift = max(0, getattr(user, "gift_seconds", 0) or 0)
    personal = paid + free + gift
    remain = ADMIN_SECONDS if is_admin else personal
    plan_name = " + ".join(PLANS[k].name for k in PLANS if k in plan_codes)
    return {"has_subscription":bool(plan_codes or future),"remaining_seconds":remain,
        "welcome_seconds":free,"paid_seconds":paid,"paid_total_seconds":total_paid,"paid_used_seconds":used_paid,
        "total_seconds":ADMIN_SECONDS if is_admin else total_paid+max(free,WELCOME_SECONDS)+gift,
        "gift_seconds":gift,"personal_seconds":personal,
        "unlimited":is_admin,"admin_limit_seconds":None,
        "permanent_seconds":permanent,
        "next_expiry_at":deadline.isoformat()+"Z" if deadline else None,
        "next_expiry_seconds":sum(p.total_seconds-p.used_seconds for p in expiring if p.ends_at == deadline),
        "active_until":max(end_dates).isoformat()+"Z" if end_dates and not permanent else None,
        "call_available_seconds":remain,
        "daily_remaining_seconds":None,"daily_limit_seconds":None,
        "future_paid_seconds":sum(p.total_seconds for p in future),
        "next_period_at":min(p.starts_at for p in future).isoformat()+"Z" if future else None,
        "plan_name":plan_name or None}
