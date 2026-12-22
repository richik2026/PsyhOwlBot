"""Read-only business statistics. No mood entries, conversation content or private profile notes."""
from datetime import datetime
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
import os
from sqlalchemy import func, or_, select, cast, String
from sqlalchemy.orm import aliased
from app.admins.models import Admin
from app.users.models import User
from app.subscriptions.models import Subscription
from app.sales.models import Sale
from app.miniapp.models import VoiceCall
from app.miniapp.entitlements import balances, active_admin_ids
from app.payments.tribute.models import PaidPackage, TributePurchase


def finite_setting(key, default, upper):
    try:
        value = Decimal(os.getenv(key) or default)
        if value.is_finite() and 0 <= value <= upper:
            return value
    except (InvalidOperation, ValueError):
        pass
    return Decimal(default)


def pricing():
    # Rates are intentionally estimates, not provider invoice costs. Change from Timeweb if desired.
    rate = finite_setting('ADMIN_VOICE_RUB_PER_MIN', '6', Decimal('10000'))
    fee = finite_setting('ADMIN_PAYMENT_FEE_PERCENT', '10', Decimal('100'))
    return rate, fee


def money(value):
    return str(Decimal(value).quantize(Decimal('0.01'), rounding=ROUND_HALF_UP))


def financial_summary(seconds, revenues, rate, fee):
    cost = Decimal(max(0, seconds)) / 60 * rate
    # Mixed currencies may not be converted without actual recorded settlement rates.
    rub = revenues.get('RUB', Decimal(0))
    converted = not any(currency != 'RUB' and value != 0 for currency, value in revenues.items())
    net = rub * (1-fee/100) - cost if converted else None
    return {'voice_cost_rub':money(cost), 'estimated_margin_rub':money(net) if net is not None else None,
            'payments': [{'currency':k, 'amount':money(v)} for k,v in sorted(revenues.items())]}


async def business_totals(session, scope, rate, fee):
    """Aggregate independent ledgers before applying user search or pagination."""
    users = await session.scalar(select(func.count(User.id)).where(*scope))
    seconds, calls, callers = (await session.execute(
        select(func.coalesce(func.sum(VoiceCall.seconds), 0), func.count(VoiceCall.id),
               func.count(func.distinct(VoiceCall.user_id)))
        .select_from(VoiceCall).join(User, User.id == VoiceCall.user_id)
        .where(*scope, VoiceCall.seconds > 0))).one()
    currency = func.upper(Sale.currency)
    sales = select(currency.label("currency"), Sale.user_id.label("buyer"),
                   Sale.amount.label("amount")).join(User, User.id == Sale.user_id).where(*scope).subquery()
    amount = sales.c.amount
    paid = amount > 0
    payers = await session.scalar(select(func.count(func.distinct(sales.c.buyer))).where(paid))
    rows = await session.execute(select(sales.c.currency, func.sum(amount).filter(paid),
        func.sum(amount).filter(amount < 0), func.count().filter(paid),
        func.count().filter(amount < 0)).group_by(sales.c.currency).order_by(sales.c.currency))
    breakdown = []
    revenues = {}
    payments = refunds = 0
    for unit, gross, negative, count, returned in rows:
        gross, negative = Decimal(gross or 0), Decimal(negative or 0)
        unit = unit or "UNKNOWN"
        revenues[unit] = gross + negative
        payments += count
        refunds += returned
        breakdown.append({"currency": unit, "gross": money(gross), "refunds": money(-negative if negative else 0),
                          "net": money(gross + negative)})
    financials = financial_summary(int(seconds), revenues, rate, fee)
    commission = revenues.get("RUB", Decimal(0)) * fee / 100
    return {**financials, "user_count": users, "payer_count": payers,
            "payment_count": payments, "refund_count": refunds, "currencies": breakdown,
            "spoken_seconds": int(seconds), "call_count": calls, "caller_count": callers,
            "estimated_fee_rub": money(commission) if financials["estimated_margin_rub"] is not None else None}


async def user_statistics(session, admin: Admin, *, owner: bool, q: str, offset: int, limit: int):
    scope = [] if owner else [User.referrer_admin_id == admin.id]
    rate, fee = pricing()
    # The ledger is shared. Only individual records use the referral filter.
    totals = await business_totals(session, [], rate, fee)
    query = q.strip().lstrip('@')
    if query:
        scope.append(or_(func.lower(User.first_name).contains(query.lower(), autoescape=True),
                         func.lower(User.username).contains(query.lower(), autoescape=True),
                         cast(User.telegram_id, String).contains(query, autoescape=True)))
    total = await session.scalar(select(func.count(User.id)).where(*scope)) or 0
    ref_admin = aliased(Admin)
    ref_user = aliased(User)
    result = await session.execute(select(User, Subscription, ref_admin.telegram_id, ref_user.first_name, ref_user.username)
        .outerjoin(Subscription, Subscription.user_id == User.id)
        .outerjoin(ref_admin, ref_admin.id == User.referrer_admin_id)
        .outerjoin(ref_user, ref_user.telegram_id == ref_admin.telegram_id)
        .where(*scope).order_by(User.created_at.desc(), User.id.desc()).offset(offset).limit(limit))
    rows = result.all()
    ids = [row[0].id for row in rows]
    seconds = dict((await session.execute(select(VoiceCall.user_id, func.coalesce(func.sum(VoiceCall.seconds), 0))
        .where(VoiceCall.user_id.in_(ids)).group_by(VoiceCall.user_id))).all()) if ids else {}
    revenues = {uid:{} for uid in ids}
    if ids:
        for uid, currency, amount in (await session.execute(select(Sale.user_id, Sale.currency, func.sum(Sale.amount))
                .where(Sale.user_id.in_(ids)).group_by(Sale.user_id, Sale.currency))).all():
            currency = (currency or 'UNKNOWN').upper()
            revenues[uid][currency] = revenues[uid].get(currency, Decimal(0)) + Decimal(amount or 0)
    now = datetime.utcnow()
    package_map = {uid:[] for uid in ids}
    lifetime_usage = {}
    if ids:
        lifetime_usage = dict((await session.execute(select(PaidPackage.user_id,func.coalesce(func.sum(PaidPackage.used_seconds),0))
            .where(PaidPackage.user_id.in_(ids)).group_by(PaidPackage.user_id))).all())
    if ids:
        packages = (await session.scalars(select(PaidPackage).join(TributePurchase,TributePurchase.id==PaidPackage.purchase_id)
            .where(PaidPackage.user_id.in_(ids),(PaidPackage.ends_at.is_(None) | (PaidPackage.ends_at>now)),TributePurchase.refunded_at.is_(None)))).all()
        for package in packages:
            package_map[package.user_id].append(package)
    admins = await active_admin_ids(session, [row[0].telegram_id for row in rows])
    users = []
    for user, sub, admin_tg, admin_name, admin_tag in rows:
        quota=balances(user,sub,now,package_map[user.id],is_admin=user.telegram_id in admins)
        active=quota["has_subscription"]
        total_paid=quota["paid_total_seconds"]
        used_paid=quota["paid_used_seconds"]
        left=quota["paid_seconds"]
        if not active and sub:
            # Preserve visibility of historical legacy usage.
            total_paid=max(0,sub.total_seconds)
            used_paid=max(0,min(total_paid,sub.used_seconds))
        free=quota["welcome_seconds"]
        spent = int(seconds.get(user.id, 0))
        users.append({'telegram_id':str(user.telegram_id), 'name':user.first_name, 'username':user.username,
            'registered_at':user.created_at.isoformat()+'Z', 'active':active, 'paid_total_seconds':total_paid,
            'paid_used_seconds':used_paid, 'paid_remaining_seconds':left, 'welcome_seconds':free,
            'is_admin':user.telegram_id in admins, 'admin_limit_seconds':quota['admin_limit_seconds'],
            'gift_seconds':quota['gift_seconds'], 'personal_seconds':quota['personal_seconds'],
            'remaining_seconds':quota['remaining_seconds'], 'spoken_seconds':spent,
            'active_until':quota['active_until'], 'plan_name':quota['plan_name'], 'future_paid_seconds':quota['future_paid_seconds'],
            'paid_spent_recorded_seconds':int(lifetime_usage.get(user.id,0))+(max(0,sub.used_seconds) if sub else 0),
            'referrer':{'telegram_id':str(admin_tg), 'name':admin_name, 'username':admin_tag} if admin_tg is not None else None,
            **financial_summary(spent, revenues[user.id], rate, fee)})
    return {'totals_scope':'all', 'totals':totals, 'can_manage':owner, 'users':users, 'total':total, 'offset':offset, 'limit':limit, 'scope':'all' if owner else 'referrals',
            'estimated_rub_per_minute':money(rate),'estimated_fee_percent':money(fee)}
