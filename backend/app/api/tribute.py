"""Authenticated Tribute Creator subscription webhook, fail closed."""
import hashlib
import hmac
import json
import os
from datetime import datetime, timezone, timedelta
from decimal import Decimal
from fastapi import APIRouter, HTTPException, Request
from sqlalchemy import select
from app.database.session import AsyncSessionLocal
from app.users.service import get_user_by_telegram_id, get_or_create_user
from app.miniapp.access import lock_user, subscription_for
from app.sales.models import Sale
from app.subscriptions.models import Subscription
from app.subscriptions.service import TOTAL_SECONDS, DAILY_LIMIT_SECONDS
from app.payments.tribute.catalog import PLANS, catalog
from app.payments.tribute.models import TributePurchase, PaidPackage
import aiohttp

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

def parse_digital(event):
    """Stable purchase ID is required for safe retries and refund matching."""
    if not isinstance(event, dict):
        raise ValueError("Invalid event")
    if event.get("name") not in {"new_digital_product","digital_product_refunded"}:
        return None
    p = event["payload"]
    uid, product, purchase, amount = (p[k] for k in ("telegram_user_id","product_id","purchase_id","amount"))
    if (type(uid) is not int or not 1 <= uid < 2**52 or type(product) is not int or not 1 <= product < 2**63
        or type(purchase) is not int or not 1 <= purchase < 2**63 or type(amount) is not int or not 0 < amount < 10**10):
        raise ValueError("Invalid digital purchase")
    currency = p["currency"].upper()
    if currency not in {"RUB","EUR","USD","XTR"}:
        raise ValueError("Unknown currency")
    amount = Decimal(amount) if currency == "XTR" else Decimal(amount)/100
    return uid, product, str(purchase), amount, currency, event["name"] == "digital_product_refunded"


async def digital_event(event):
    try:
        uid, product, purchase, amount, currency, refund = parse_digital(event)
    except (ValueError, KeyError, TypeError, AttributeError):
        raise HTTPException(422,"Unexpected digital purchase format") from None
    # Match the merchant catalog, not the public slug or product title supplied by a caller.
    # Known payment/refund IDs remain valid even if the merchant later hides a product.
    async with AsyncSessionLocal() as db:
        existing = await db.get(TributePurchase,purchase)
        if existing:
            user = await get_user_by_telegram_id(db,uid)
            if not user or existing.user_id != user.id or existing.product_id != product:
                raise HTTPException(409,"Purchase identity mismatch")
            await lock_user(db,user.id)
            existing = await db.get(TributePurchase,purchase,populate_existing=True)
            if not refund or existing.refunded_at:
                return {"status":"already_processed"}
            if existing.amount != amount or existing.currency != currency:
                raise HTTPException(422,"Refund amount mismatch")
            existing.refunded_at = datetime.utcnow()
            sale = await db.scalar(select(Sale).where(Sale.provider_payment_id=="tribute-product:"+purchase))
            if sale:
                db.add(Sale(user_id=user.id,admin_id=sale.admin_id,provider="tribute",
                    provider_payment_id="tribute-refund:"+purchase, amount=-existing.amount,currency=existing.currency))
            await db.commit()
            return {"status":"refunded"}

        try:
            products = await catalog()
        except (aiohttp.ClientError, TimeoutError, ValueError, TypeError, AttributeError):
            raise HTTPException(503,"Merchant catalog unavailable") from None
        match = next(((PLANS[code],row) for code,row in products.items() if row["id"]==product),None)
        if not match:
            # Retry later if the catalog is not complete/configured. Do not silently
            # acknowledge a real sale that cannot yet be mapped.
            raise HTTPException(503,"Digital product not verified")
        plan, row = match
        if plan.code=="premium" and os.getenv("TRIBUTE_PREMIUM_ENABLED")!="true":
            raise HTTPException(503,"Premium product terms not confirmed")
        if not ((currency=="RUB" and amount==Decimal(plan.rub_kopecks)/100)
                or (currency=="XTR" and row["stars"] is not None and amount==row["stars"])):
            raise HTTPException(422,"Digital purchase price mismatch")
        user, _ = await get_or_create_user(db,telegram_id=uid)
        user = await lock_user(db,user.id)
        # Lock the user BEFORE checking purchase identity again. All quota and
        # payment mutations take the same lock, including concurrent webhook retries.
        existing = await db.get(TributePurchase,purchase,populate_existing=True)
        if existing:
            if existing.user_id!=user.id or existing.product_id!=product:
                raise HTTPException(409,"Purchase identity mismatch")
            if refund and not existing.refunded_at:
                if existing.amount!=amount or existing.currency!=currency:
                    raise HTTPException(422,"Refund amount mismatch")
                existing.refunded_at = datetime.utcnow()
                sale = await db.scalar(select(Sale).where(Sale.provider_payment_id=="tribute-product:"+purchase))
                if sale:
                    db.add(Sale(user_id=user.id,admin_id=sale.admin_id,provider="tribute",provider_payment_id="tribute-refund:"+purchase,amount=-existing.amount,currency=currency))
                await db.commit()
                return {"status":"refunded"}
            return {"status":"already_processed"}
        now = datetime.utcnow()
        db.add(TributePurchase(id=purchase,user_id=user.id,product_id=product,plan=plan.code,
            amount=amount,currency=currency,purchased_at=now,refunded_at=now if refund else None))
        await db.flush()
        if refund:  # refund may arrive before the purchase delivery
            await db.commit()
            return {"status":"refunded"}
        db.add(Sale(user_id=user.id,admin_id=user.referrer_admin_id,provider="tribute",
            provider_payment_id="tribute-product:"+purchase,amount=amount,currency=currency))
        for index in range(plan.periods):
            start = now+timedelta(days=index*plan.days)
            db.add(PaidPackage(purchase_id=purchase,user_id=user.id,plan=plan.code,
                starts_at=start,ends_at=start+timedelta(days=plan.days) if plan.days else None,
                total_seconds=plan.seconds,used_seconds=0))
        await db.commit()
        return {"status":"ok"}


@router.post("/webhook")
async def webhook(request: Request):
    key = os.getenv("TRIBUTE_API_KEY", "")
    sub_id = os.getenv("TRIBUTE_SUBSCRIPTION_ID", "")
    period_id = os.getenv("TRIBUTE_PERIOD_ID", "")
    if not key:
        raise HTTPException(503, "Tribute is not configured")
    body = await request.body()
    if len(body) > 65536:
        raise HTTPException(413, "Payload too large")
    if not verify_signature(body, request.headers.get("trbt-signature"), key):
        raise HTTPException(403, "Invalid signature")
    try:
        event = json.loads(body)
        if not isinstance(event, dict):
            raise ValueError("Invalid event")
    except (ValueError, TypeError):
        raise HTTPException(422,"Invalid JSON") from None
    if event.get("name") in {"new_digital_product","digital_product_refunded"}:
        return await digital_event(event)
    if not sub_id or not period_id:
        return {"status":"ignored"}
    try:
        purchase = parse_purchase(event, sub_id, period_id)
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
            sub.chat_used = 0
            sub.daily_limit_seconds = DAILY_LIMIT_SECONDS
        await db.commit()
    return {"status":"ok"}
