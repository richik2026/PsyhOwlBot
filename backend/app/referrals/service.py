import secrets

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from app.admins.models import Admin
from app.referrals.models import ReferralLink


async def get_referral_by_code(session: AsyncSession, code: str) -> ReferralLink | None:
    return await session.scalar(select(ReferralLink).where(ReferralLink.code == code))


async def get_or_create_admin_referral(session: AsyncSession, admin: Admin) -> ReferralLink:
    # Serialize first-time creation even when bot and Mini App are used concurrently.
    # Preserve the oldest code if historic duplicate links exist (all remain valid).
    await session.execute(select(Admin.id).where(Admin.id == admin.id).with_for_update())
    link = await session.scalar(select(ReferralLink).where(ReferralLink.admin_id == admin.id)
        .order_by(ReferralLink.id.asc()).limit(1))
    if link is not None:
        return link

    for _ in range(5):
        code = f"adm_{secrets.token_urlsafe(8)}"
        link_id = await session.scalar(insert(ReferralLink).values(admin_id=admin.id, code=code)
            .on_conflict_do_nothing(index_elements=[ReferralLink.code]).returning(ReferralLink.id))
        if link_id is not None:
            return await session.get(ReferralLink, link_id)
    raise RuntimeError("Unable to generate unique referral code")


async def resolve_referrer_admin_id(session: AsyncSession, start_parameter: str | None,
                                    visitor_telegram_id: int | None = None) -> int | None:
    if not start_parameter or not start_parameter.startswith("adm_") or len(start_parameter) > 64:
        return None
    link = await get_referral_by_code(session, start_parameter)
    if link is None:
        return None
    admin = await session.get(Admin, link.admin_id)
    if admin is None or not admin.is_active or admin.telegram_id == visitor_telegram_id:
        return None
    return admin.id


def build_referral_url(bot_username: str, code: str) -> str:
    username = bot_username.lstrip("@")
    return f"https://t.me/{username}?start={code}"
