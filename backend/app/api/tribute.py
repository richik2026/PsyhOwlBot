"""Authenticated Tribute Creator subscription webhook, fail closed."""
import hashlib
import hmac
import json
import os
from datetime import datetime, timezone
from decimal import Decimal
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select
from app.database.session import AsyncSessionLocal
from app.users.service import get_user_by_telegram_id
from app.miniapp.access import lock_user, subscription_for
from app.sales.models import Sale
from app.subscriptions.models import Subscription
from app.subscriptions.service import TOTAL_SECONDS, DAILY_LIMIT_SECONDS

router = APIRouter(prefix="/tribute", tags=["tribute"])

def verify_signature(body, signature, key):
    return bool(key and signature and hmac.compare_digest(
        hmac.new(key.encode(), body, hashlib.sha256).hexdigest(), signature))

def parse_purchase(event, subscription_id, period_id):
    """Match only the configured Tribute subscription and paid monthly period."""
    if not isinstance(event, dict):
        raise ValueError("Invalid event")
    if event.get("name") not in {"new_subscription", "renewed_subscription"}:
        return None
    p = event["payload"]
    if str(p["subscription_id"]) != subscription_id or str(p["period_id"]) != period_id:
        return None
    if p.get("type", "regular") != "regular":
        return None
    uid = p["telegram_user_id"]
    amount = p["amount"]
    if type(uid) is not int or not 1 <= uid < 2**52 or type(amount) is not int or amount <= 0:
        raise ValueError("Invalid payment")
    currency = str(p["currency"]).upper()
    if currency not in {"RUB", "EUR", "USD", "XTR"}:
        raise ValueError("Unsupported currency")
    expiry = datetime.fromisoformat(p["expires_at"].replace("Z","+00:00"))
    if expiry.tzinfo is None:
        raise ValueError("Expiry missing timezone")
    expiry = expiry.astimezone(timezone.utc).replace(tzinfo=None)
    # A renewal may be retried under a new delivery timestamp. Deduplicate by
    # subscriber, configured plan and actual paid-through date.
    payment_id = "tribute:" + hashlib.sha256(
        f"{uid}:{subscription_id}:{period_id}:{expiry.isoformat()}".encode()).hexdigest()
    return uid, Decimal(amount) if currency == "XTR" else Decimal(amount)/100, currency, expiry, payment_id

@router.post("/webhook")
async def webhook(request: Request):
    key = os.getenv("TRIBUTE_API_KEY", "")
    sub_id = os.getenv("TRIBUTE_SUBSCRIPTION_ID", "")
    period_id = os.getenv("TRIBUTE_PERIOD_ID", "")
    if not key or not sub_id or not period_id:
        raise HTTPException(503, "Tribute is not configured")
    body = await request.body()
    if len(body) > 65536:
        raise HTTPException(413, "Payload too large")
    if not verify_signature(body, request.headers.get("trbt-signature"), key):
        raise HTTPException(403, "Invalid signature")
    try:
        purchase = parse_purchase(json.loads(body), sub_id, period_id)
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(422, "Unexpected Tribute payment format") from None
    if not purchase:
        # Cancellation stops renewal; the already paid period remains valid.
        return {"status":"ignored"}
    uid, amount, currency, expiry, payment_id = purchase
    async with AsyncSessionLocal() as db:
        user = await get_user_by_telegram_id(db, uid)
        if not user:
            raise HTTPException(409, "Subscriber must open the bot first")
        user = await lock_user(db, user.id)
        if await db.scalar(select(Sale.id).where(Sale.provider_payment_id == payment_id)):
            return {"status":"already_processed"}
        sub = await subscription_for(db, user.id, True)
        now = datetime.utcnow()
        if expiry <= now or (sub and expiry <= sub.active_until):
            return {"status":"stale"}
        db.add(Sale(user_id=user.id, admin_id=user.referrer_admin_id,
                    provider="tribute", provider_payment_id=payment_id,
                    amount=amount, currency=currency))
        if sub is None:
            db.add(Subscription(user_id=user.id, active_until=expiry,
                total_seconds=TOTAL_SECONDS, used_seconds=0, daily_limit_seconds=DAILY_LIMIT_SECONDS))
        else:
            sub.active_until = expiry
            sub.total_seconds = TOTAL_SECONDS
            sub.used_seconds = 0
            sub.daily_limit_seconds = DAILY_LIMIT_SECONDS
        await db.commit()
    return {"status":"ok"}
