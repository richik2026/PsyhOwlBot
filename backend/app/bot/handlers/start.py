import logging
from pathlib import Path
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from aiogram import F, Router
from aiogram.exceptions import TelegramBadRequest, TelegramNetworkError
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message, FSInputFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admins.service import ensure_whitelist_admin
from app.bot.keyboards.main import main_menu, new_user_menu
from app.referrals.service import resolve_referrer_admin_id
from app.subscriptions.models import Subscription
from app.users.service import get_or_create_user
from app.miniapp.entitlements import balances, packages_for, day_for

router = Router()

SUBSCRIBER_WELCOME_IMAGE = "app/bot/assets/krish-welcome-subscriber.jpg"
UNSUBSCRIBED_WELCOME_IMAGE = "app/bot/assets/krish-welcome-unsubscribed.jpg"

NEW_USER_WELCOME = (
    "<b>Привет! Я рад тебя видеть</b>💌\n\n"
    "Меня зовут Криш. Я - Совёнок психолог🦉\n\n"
    "Со мной ты можешь:\n\n"
    "🤎 Поделиться переживаниями\n"
    "🌿 Разобраться в своих чувствах\n"
    "💭 Поговорить о том, что трудно обсудить с другими\n\n"
    "☕️ Или просто поболтать после долгого дня\n\n"
    "Не обязательно знать, с чего начать. Просто расскажи, как ты себя чувствуешь🫶"
)


def minutes_text(seconds: int) -> str:
    mins, secs = divmod(max(0, seconds), 60)
    return f"{mins:,}".replace(",", " ") + (f" мин {secs} сек" if secs else " мин")


def subscriber_caption(subscription: Subscription, welcome_seconds: int, plan_name="Совёнок Plus", daily_left=None, future_seconds=0) -> str:
    left = max(0, subscription.total_seconds - subscription.used_seconds)
    if subscription.active_until is None:
        return ("<b>С возвращением! Рад, что ты здесь</b> 🦉\n\n"
                f"На разговоры осталось <b>{minutes_text(left + welcome_seconds)}</b>.\n"
                "Можешь говорить сколько захочешь в пределах остатка или продолжить позже.")
    end = subscription.active_until.replace(tzinfo=timezone.utc).astimezone(ZoneInfo("Europe/Moscow"))
    months = ("января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря")
    until = f"{end.day} {months[end.month-1]} {end.year}"
    free_line = f"\n🎁 Подарочные минуты: <b>{minutes_text(welcome_seconds)}</b>\n" if welcome_seconds else ""
    daily_line = f"Сегодня доступно: <b>{minutes_text(daily_left)}</b> (МСК)\n" if daily_left is not None else ""
    future_line = f"Следующие периоды: <b>{minutes_text(future_seconds)}</b>\n" if future_seconds else ""
    return (
        "<b>С возвращением! Рад, что ты здесь</b> 🦉\n\n"
        "Как прошёл твой день? Хочешь поделиться мыслями, поговорить о переживаниях или просто немного поболтать?\n\n"
        f"👑 <b>Твоя подписка «{plan_name}» активна</b>\n\n"
        f"🎙 Осталось: <b>{minutes_text(left)} из {minutes_text(subscription.total_seconds)}</b>\n"
        f"{free_line}{daily_line}{future_line}\n"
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
    await ensure_whitelist_admin(session, telegram_id=uid, username=message.from_user.username)
    user, _ = await get_or_create_user(session, telegram_id=uid, username=message.from_user.username,
        first_name=message.from_user.first_name, referrer_admin_id=referrer_admin_id)
    subscription = await get_subscription(session, user.id)
    now = datetime.utcnow()
    packages = await packages_for(session,user.id,now)
    day = await day_for(session,user.id,now)
    quota = balances(user,subscription,now,packages,day.seconds if day else 0)
    active = quota["has_subscription"]
    # Preserve both banners and personalized captions; the menu is universal.
    if active:
        from types import SimpleNamespace
        summary = SimpleNamespace(total_seconds=quota["paid_total_seconds"],
            used_seconds=quota["paid_used_seconds"],active_until=datetime.fromisoformat(quota["active_until"].removesuffix("Z")) if quota["active_until"] else None)
        caption = subscriber_caption(summary,user.welcome_seconds + quota["gift_seconds"],quota["plan_name"] or "Совёнок",
            quota["daily_remaining_seconds"],quota["future_paid_seconds"])
    else:
        caption=NEW_USER_WELCOME
    image = SUBSCRIBER_WELCOME_IMAGE if active else UNSUBSCRIBED_WELCOME_IMAGE
    markup = main_menu()
    await session.commit()
    await message.answer_photo(FSInputFile(image), caption=caption, parse_mode="HTML", reply_markup=markup)


ABOUT_IMAGE = Path(__file__).resolve().parents[1] / "assets" / "krish-about.jpg"

ABOUT_OWL = """<b>Криш — персональный психологический собеседник нового поколения</b>, объединяющий современные технологии искусственного интеллекта, достижения научной психологии и индивидуальный подход к каждому человеку.

В основе его подготовки лежат научные исследования и образовательные материалы пяти ведущих университетов мира в области психологии.

🎓 <b>University of Cambridge</b> — Кембридж
🎓 <b>Stanford University</b> — Стэнфорд
🎓 <b>University of California, Berkeley</b> — Беркли
🎓 <b>Princeton University</b> — Принстон
🎓 <b>Harvard University</b> — Гарвард

<b>Как работает Криш?</b>

В общении Криш использует элементы современных психологических подходов.

▫️ <b>Когнитивно-поведенческая терапия (КПТ)</b> — работа с тревожными мыслями, внутренними убеждениями и привычными моделями поведения.

▫️ <b>Эмоционально-фокусированный подход</b> — понимание собственных чувств, эмоциональных потребностей и отношений с близкими.

▫️ <b>Терапия принятия и ответственности (ACT)</b> — развитие психологической гибкости и понимание собственных ценностей.

▫️ <b>Гуманистическая психология</b> — бережное отношение к личности, её переживаниям и индивидуальному жизненному опыту.

<b>Что делает Криша особенным?</b>

Криш внимательно относится к деталям твоей истории, запоминает важные моменты предыдущих бесед и постепенно знакомится с твоим характером, переживаниями и особенностями мировосприятия.

Он умеет задавать деликатные вопросы, замечать повторяющиеся закономерности и помогать взглянуть на привычные ситуации с другой стороны. А когда тебе просто необходимо выговориться — выслушает без осуждения и непрошеных советов.

С ним можно обсуждать отношения, одиночество, тревогу, самооценку, эмоциональное выгорание, внутренние конфликты и даже то, о чём годами было трудно рассказать кому-либо."""


# Keep buttons on previously sent welcome messages working.
@router.callback_query(F.data.in_({"welcome_help", "welcome_about"}))
async def welcome_about(callback: CallbackQuery):
    await callback.answer()
    # The full description exceeds the photo caption limit.
    try:
        await callback.message.answer_photo(FSInputFile(ABOUT_IMAGE), disable_notification=True)
    except (OSError, TelegramBadRequest, TelegramNetworkError):
        logging.getLogger(__name__).warning("Could not send About banner")
    await callback.message.answer(ABOUT_OWL, parse_mode="HTML", reply_markup=new_user_menu())
