"""Server-authorized Telegram Mini App administration."""
from uuid import UUID
import hashlib
import hmac
import json
import os
import time
from urllib.parse import parse_qsl

from fastapi import APIRouter, HTTPException, Response
from pydantic import BaseModel, Field
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy import func, select, text
from sqlalchemy.orm import aliased

from app.admins.models import Admin
from app.admins.service import MAIN_ADMIN_TELEGRAM_ID, appoint_admin, ensure_main_admin, get_admin_by_telegram_id
from app.database.session import AsyncSessionLocal
from app.sales.models import Sale
from app.users.models import User, MinuteGrant
from app.admins.user_stats import user_statistics
from app.referrals.service import get_or_create_admin_referral, build_referral_url
from app.payments.tribute.catalog import merchant_status, PACKS, PLANS

router = APIRouter(prefix="/miniapp/admin", tags=["miniapp-admin"])
MAX_TELEGRAM_ID = (1 << 52) - 1
MAX_AUTH_AGE = 3600


class AuthRequest(BaseModel):
    init_data: str = Field(min_length=1, max_length=16384)


class StatsRequest(AuthRequest):
    q: str = Field(default="", max_length=100)
    offset: int = Field(default=0, ge=0)
    limit: int = Field(default=25, ge=1, le=50)


class AddRequest(AuthRequest):
    telegram_id: str = Field(min_length=1, max_length=16)


def verified_user_id(init_data: str, token: str, now: int | None = None) -> int:
    """Authenticate signed Telegram initData; never trust initDataUnsafe."""
    if not token:
        raise HTTPException(503, "Авторизация не настроена")
    try:
        pairs = parse_qsl(init_data, keep_blank_values=True, strict_parsing=True, max_num_fields=40)
        data = dict(pairs)
        if len(data) != len(pairs):
            raise ValueError("Duplicate key")
        received = data.pop("hash")
        check = "\n".join(f"{key}={value}" for key, value in sorted(data.items()))
        secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
        expected = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        if not hmac.compare_digest(received, expected):
            raise ValueError("Signature")
        age = (int(time.time()) if now is None else now) - int(data["auth_date"])
        if age < -30 or age > MAX_AUTH_AGE:
            raise ValueError("Expired")
        user_id = json.loads(data["user"])["id"]
        if type(user_id) is not int or not 1 <= user_id <= MAX_TELEGRAM_ID:
            raise ValueError("Invalid user ID")
        return user_id
    except (ValueError, KeyError, TypeError, UnicodeError, AttributeError):
        raise HTTPException(401, "Открой Mini App заново в Telegram") from None


def actor_id(payload: AuthRequest, response: Response) -> int:
    response.headers["Cache-Control"] = "no-store"
    return verified_user_id(payload.init_data, os.getenv("BOT_TOKEN", ""))


async def find_admin(session, telegram_id: int):
    # Only the existing fixed owner ID may bootstrap the main administrator.
    admin = await get_admin_by_telegram_id(session, telegram_id)
    if telegram_id == MAIN_ADMIN_TELEGRAM_ID and (
        admin is None or not admin.is_active or admin.role != "SUPER_ADMIN"
    ):
        await session.execute(text("SELECT pg_advisory_xact_lock(74328901)"))
        admin = await ensure_main_admin(session)
        await session.commit()
    if admin is None or not admin.is_active or admin.role not in {"ADMIN", "SUPER_ADMIN"}:
        return None
    return admin


@router.post("/access")
async def access(payload: AuthRequest, response: Response):
    telegram_id = actor_id(payload, response)
    async with AsyncSessionLocal() as session:
        admin = await find_admin(session, telegram_id)
        return {"is_admin": admin is not None, "can_add": bool(admin and telegram_id == MAIN_ADMIN_TELEGRAM_ID)}


@router.post("/dashboard")
async def dashboard(payload: AuthRequest, response: Response):
    telegram_id = actor_id(payload, response)
    async with AsyncSessionLocal() as session:
        admin = await find_admin(session, telegram_id)
        if admin is None:
            raise HTTPException(403, "Недостаточно прав")
        invited = await session.scalar(select(func.count(User.id)).where(User.referrer_admin_id == admin.id))
        paid = await session.scalar(select(func.count(func.distinct(Sale.user_id))).where(Sale.admin_id == admin.id))
        sales = await session.execute(
            select(Sale.currency, func.sum(Sale.amount)).where(Sale.admin_id == admin.id).group_by(Sale.currency).order_by(Sale.currency)
        )
        revenue = [{"currency": currency, "amount": str(amount)} for currency, amount in sales.all()]
        # Separate aggregate avoids multiplying referral counts by payment counts.
        counts = select(User.referrer_admin_id.label("admin_id"), func.count(User.id).label("invited")).group_by(User.referrer_admin_id).subquery()
        admin_user = aliased(User)
        count = func.coalesce(counts.c.invited, 0)
        ranking = await session.execute(
            select(Admin.id, admin_user.username, count.label("invited"))
            .outerjoin(counts, counts.c.admin_id == Admin.id)
            .outerjoin(admin_user, admin_user.telegram_id == Admin.telegram_id)
            .where(Admin.is_active.is_(True), Admin.role.in_(["ADMIN", "SUPER_ADMIN"]))
            .order_by(count.desc(), Admin.id.asc())
        )
        leaders = []
        own_place = None
        for position, row in enumerate(ranking.all(), 1):
            if row.id == admin.id:
                own_place = position
            if position <= 100:
                leaders.append({"place": position, "name": f"@{row.username}" if row.username else f"Администратор #{row.id}", "invited": row.invited, "is_me": row.id == admin.id})
        referral = await get_or_create_admin_referral(session, admin)
        referral_url = build_referral_url(os.getenv("BOT_USERNAME") or "PsyhOwlBot", referral.code)
        await session.commit()
        return {
            "referral_url": referral_url,
            "tribute_status": await merchant_status() if telegram_id==MAIN_ADMIN_TELEGRAM_ID else None,
            "role": admin.role,
            "can_add": telegram_id == MAIN_ADMIN_TELEGRAM_ID,
            "invited": invited,
            "paid_users": paid,
            "revenue": revenue,
            "rank": own_place,
            "leaders": leaders,
        }


@router.post("/add")
async def add_admin(payload: AddRequest, response: Response):
    telegram_id = actor_id(payload, response)
    if telegram_id != MAIN_ADMIN_TELEGRAM_ID:
        raise HTTPException(403, "Добавлять администраторов может только владелец")
    if not payload.telegram_id.isascii() or not payload.telegram_id.isdecimal():
        raise HTTPException(422, "Введи числовой Telegram User ID")
    target = int(payload.telegram_id)
    if not 1 <= target <= MAX_TELEGRAM_ID or target == MAIN_ADMIN_TELEGRAM_ID:
        raise HTTPException(422, "Некорректный User ID")
    async with AsyncSessionLocal() as session:
        # Serialize appointments made through this endpoint.
        await session.execute(text("SELECT pg_advisory_xact_lock(74328902)"))
        existing = await get_admin_by_telegram_id(session, target)
        if existing and existing.is_active:
            raise HTTPException(409, "Этот администратор уже назначен")
        if existing and existing.role == "SUPER_ADMIN":
            raise HTTPException(409, "Нельзя менять роль супер-администратора")
        await appoint_admin(session, actor_telegram_id=telegram_id, target_telegram_id=target, role="ADMIN")
        await session.commit()
        return {"ok": True, "telegram_id": str(target), "role": "ADMIN"}



@router.post("/users")
async def users(payload: StatsRequest, response: Response):
    telegram_id = actor_id(payload, response)
    async with AsyncSessionLocal() as session:
        admin = await find_admin(session, telegram_id)
        if admin is None:
            raise HTTPException(403, "Недостаточно прав")
        return await user_statistics(session, admin, owner=telegram_id == MAIN_ADMIN_TELEGRAM_ID,
                                     q=payload.q, offset=payload.offset, limit=payload.limit)


class GrantRequest(AddRequest):
    request_id: UUID
    plan: str = Field(max_length=20)


@router.post("/grant")
async def grant_minutes(payload: GrantRequest, response: Response):
    actor = actor_id(payload, response)
    if actor != MAIN_ADMIN_TELEGRAM_ID:
        raise HTTPException(403, "Выдавать минуты может только владелец")
    if not payload.telegram_id.isascii() or not payload.telegram_id.isdecimal():
        raise HTTPException(422, "Некорректный User ID")
    target = int(payload.telegram_id)
    if not 1 <= target <= MAX_TELEGRAM_ID or payload.plan not in PACKS:
        raise HTTPException(422, "Проверь пользователя и пакет")
    seconds = PLANS[payload.plan].seconds
    key = str(payload.request_id)
    async with AsyncSessionLocal() as session:
        user = await session.scalar(select(User).where(User.telegram_id == target).with_for_update())
        if not user:
            raise HTTPException(404, "Пользователь не найден")
        stmt = insert(MinuteGrant).values(request_id=key, user_id=user.id,
            actor_telegram_id=actor, plan=payload.plan, seconds=seconds)
        created = await session.scalar(stmt.on_conflict_do_nothing(
            index_elements=[MinuteGrant.request_id]).returning(MinuteGrant.request_id))
        if created:
            user.gift_seconds += seconds
        else:
            prior = await session.get(MinuteGrant, key)
            if not prior or prior.user_id != user.id or prior.plan != payload.plan:
                raise HTTPException(409, "Этот запрос уже использован")
            seconds = prior.seconds
        await session.commit()
        return {"ok":True, "seconds":seconds, "already_granted":not created}
