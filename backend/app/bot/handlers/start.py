from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message, FSInputFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admins.service import ensure_whitelist_admin
from app.bot.keyboards.main import main_menu, new_user_menu
from app.referrals.service import resolve_referrer_admin_id
from app.subscriptions.models import Subscription
from app.users.service import get_or_create_user

router = Router()

SUBSCRIBER_WELCOME_IMAGE = "app/bot/assets/krish-welcome-subscriber.jpg"
UNSUBSCRIBED_WELCOME_IMAGE = "app/bot/assets/krish-welcome-unsubscribed.jpg"

NEW_USER_WELCOME = (
    "<b>Привет! Я так рад, что ты здесь</b> 🦉\n\n"
    "Меня зовут Криш. Я твой Совёнок — ИИ-друг, с которым можно открыто поговорить о том, что тебя волнует.\n\n"
    "Со мной ты можешь:\n\n"
    "🤎 Поделиться переживаниями\n\n"
    "🌿 Разобраться в своих чувствах\n\n"
    "💭 Поговорить о том, что трудно обсудить с другими\n\n"
    "☕ Или просто поболтать после долгого дня\n\n"
    "Не обязательно знать, с чего начать. Просто расскажи, как ты себя чувствуешь.\n\n"
    "<b>Ну что, познакомимся поближе?</b>"
)


def minutes_text(seconds: int) -> str:
    mins, secs = divmod(max(0, seconds), 60)
    return f"{mins:,}".replace(",", " ") + (f" мин {secs} сек" if secs else " мин")


def subscriber_caption(subscription: Subscription, welcome_seconds: int) -> str:
    left = max(0, subscription.total_seconds - subscription.used_seconds)
    end = subscription.active_until.replace(tzinfo=timezone.utc).astimezone(ZoneInfo("Europe/Moscow"))
    months = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря")
    until = f"{end.day} {months[end.month-1]} {end.year}"
    # The current activated backend catalog contains only the monthly Plus entitlement.
    free_line = f"\n🎁 Подарочные минуты: <b>{minutes_text(welcome_seconds)}</b>\n" if welcome_seconds else ""
    return (
        "<b>С возвращением! Рад, что ты здесь</b> 🦉\n\n"
        "Как прошёл твой день? Хочешь поделиться мыслями, поговорить о переживаниях или просто немного поболтать?\n\n"
        "👑 <b>Твоя подписка «Совёнок Plus» активна</b>\n\n"
        f"🎙 Осталось: <b>{minutes_text(left)} из {minutes_text(subscription.total_seconds)}</b>\n"
        f"{free_line}\n"
        f"📅 Подписка действует до: <b>{until}</b> (МСК)\n\n"
        "Я внимательно тебя выслушаю. ♡"
    )


async def get_subscription(session: AsyncSession, user_id: int):
    return await session.scalar(select(Subscription).where(Subscription.user_id == user_id))


@router.message(CommandStart())
async def start_handler(message: Message, session: AsyncSession):
    args = (message.text or "").split(maxsplit=1)
    start_parameter = args[1] if len(args) > 1 else None
    uid = message.from_user.id
    # A missing/invalid code never creates attribution. A self-referral is also ignored.
    referrer_admin_id = await resolve_referrer_admin_id(session, start_parameter, uid)
    admin = await ensure_whitelist_admin(session, telegram_id=uid, username=message.from_user.username)
    user, _ = await get_or_create_user(session, telegram_id=uid, username=message.from_user.username,
        first_name=message.from_user.first_name, referrer_admin_id=referrer_admin_id)
    subscription = await get_subscription(session, user.id)
    is_admin = bool(admin and admin.is_active and admin.role in {"ADMIN", "SUPER_ADMIN"})
    active = bool(subscription and subscription.active_until > datetime.utcnow())
    # Compute before commit and retain the established inline keyboards for each group.
    caption = subscriber_caption(subscription, user.welcome_seconds) if active else NEW_USER_WELCOME
    image = SUBSCRIBER_WELCOME_IMAGE if active else UNSUBSCRIBED_WELCOME_IMAGE
    markup = main_menu(is_admin=is_admin, has_subscription=active) if is_admin or active else new_user_menu()
    await session.commit()
    await message.answer_photo(FSInputFile(image), caption=caption, parse_mode="HTML", reply_markup=markup)


@router.callback_query(F.data == "welcome_help")
async def welcome_help(callback: CallbackQuery):
    await callback.answer()
    await callback.message.answer(
        "<b>✨ Как я могу помочь?</b>\n\n"
        "Если тебе трудно начать, попробуй назвать то, что чувствуешь, "
        "рассказать о своём дне или подумать, чего тебе сейчас не хватает.\n\n"
        "В Mini App можно познакомиться с дневником эмоций и практиками поддержки. "
        "Голосовое общение доступно при подключении ИИ и наличии минут.",
        parse_mode="HTML", reply_markup=new_user_menu(),
    )


@router.callback_query(F.data == "welcome_about")
async def welcome_about(callback: CallbackQuery):
    await callback.answer()
    await callback.message.answer(
        "<b>🦉 О Совёнке</b>\n\n"
        "Меня зовут Криш. Я ИИ-компаньон, созданный для спокойного общения "
        "и размышлений о своих чувствах.\n\n"
        "В моей компании можно начать с простого знакомства, а если возникнут "
        "вопросы о приложении — нажми «Поддержка».",
        parse_mode="HTML", reply_markup=new_user_menu(),
    )
