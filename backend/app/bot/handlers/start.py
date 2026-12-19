from datetime import datetime

from aiogram import F, Router
from aiogram.filters import CommandStart
from aiogram.types import CallbackQuery, Message, FSInputFile
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.admins.service import ensure_whitelist_admin
from app.bot.keyboards.main import main_menu, new_user_menu
from app.referrals.service import resolve_referrer_admin_id
from app.subscriptions.models import Subscription
from app.subscriptions.service import has_active_access, remaining_seconds
from app.users.service import get_or_create_user

router = Router()

WELCOME_IMAGE = "app/bot/assets/Sovenok_Psiholog_Welcome_1280x720.jpg"


NEW_USER_WELCOME = (
    "<b>Привет! Я так рад, что ты здесь</b> 🦉\n\n"
    "Меня зовут Криш. Я твой Совёнок — ИИ-друг, с которым можно открыто поговорить о том, что тебя волнует.\n\n"
    "Со мной ты можешь:\n\n"
    "🤎 Поделиться переживаниями\n\n"
    "🌿 Разобраться в своих чувствах\n\n"
    "💭 Поговорить о том, что трудно обсудить с другими\n\n"
    "☕ Или просто поболтать после долгого дня\n\n"
    "Не обязательно знать, с чего начать. Просто расскажи, как ты себя чувствуешь.\n\n"
    "<b>Ну что, познакомимся поближе?</b>\n\n"
    "Я искусственный интеллект и не заменяю профессионального психолога."
)


async def get_subscription(session: AsyncSession, user_id: int):
    result = await session.execute(select(Subscription).where(Subscription.user_id == user_id))
    return result.scalar_one_or_none()


@router.message(CommandStart())
async def start_handler(message: Message, session: AsyncSession):
    args = (message.text or "").split(maxsplit=1)
    start_parameter = args[1] if len(args) > 1 else None

    try:
        referrer_admin_id = await resolve_referrer_admin_id(session, start_parameter)
    except Exception:
        referrer_admin_id = None

    admin = await ensure_whitelist_admin(
        session,
        telegram_id=message.from_user.id,
        username=message.from_user.username,
    )

    user, created = await get_or_create_user(
        session,
        telegram_id=message.from_user.id,
        username=message.from_user.username,
        first_name=message.from_user.first_name,
        referrer_admin_id=referrer_admin_id,
    )

    subscription = await get_subscription(session, user.id)
    is_admin = bool(admin and admin.is_active and admin.role in {"ADMIN", "SUPER_ADMIN"})
    await session.commit()

    # Show the new onboarding only when a regular user's record is first created.
    # Existing users and admins keep their original welcome and menu.
    if created and not is_admin:
        await message.answer(
            NEW_USER_WELCOME,
            parse_mode="HTML",
            reply_markup=new_user_menu(),
        )
        return

    name = message.from_user.first_name or message.from_user.username or "друг"

    if is_admin:
        hours = "2222"
        finish = "Никогда"
    elif has_active_access(subscription):
        hours = str(remaining_seconds(subscription) // 3600)
        finish = f"{max(0, (subscription.active_until - datetime.utcnow()).days)} дней"
    else:
        hours = None
        finish = None

    if hours:
        text = (
            f"<b>Добро пожаловать, {name}</b>! 🦉\n\n"
            "Меня зовут Криш, и я очень рад приветствовать тебя 🫂\n"
            "━━━━━━━━━━━━━━\n"
            "🔶 Подписка: <u><i>Активна</i></u>✅\n"
            f"🔶 Доступно: <u><i>{hours} часов</i></u> разговора со мной ⌛️\n"
            "━━━━━━━━━━━━━━\n"
            f"Подписка закончится через: <u><i>{finish}</i></u>. 🗓"
        )
    else:
        text = (
            f"Добро пожаловать, <b>{name}</b>! 🦉\n\n"
            "🤍 <b>Меня зовут Криш</b>\n\n"
            "Я — современный инновационный психологический друг 🦉"
            "Меня обучали на материалах лучших мировых университетов, таких как:\n"
            "----------------------\n"
            "📚 Yale University — Introduction to Psychology (Paul Bloom)\n"
            "📚 MIT — Introduction to Psychology (9.00SC)\n"
            "📚 Cognitive Psychology / Human Behavior (Stanford University)\n"
            "----------------------\n\n"
            "🌍 И многих других!"
        )

    await message.answer_photo(
        FSInputFile(WELCOME_IMAGE),
        caption=text,
        parse_mode="HTML",
        reply_markup=main_menu(is_admin=is_admin, has_subscription=bool(hours)),
    )


@router.callback_query(F.data == "welcome_help")
async def welcome_help(callback: CallbackQuery):
    await callback.answer()
    await callback.message.answer(
        "<b>✨ Как я могу помочь?</b>\n\n"
        "Если тебе трудно начать, попробуй назвать то, что чувствуешь, "
        "рассказать о своём дне или подумать, чего тебе сейчас не хватает.\n\n"
        "В Mini App можно познакомиться с дневником эмоций и практиками поддержки. "
        "Голосовое общение и долговременная память ещё в разработке.\n\n"
        "Я не заменяю профессионального психолога.",
        parse_mode="HTML",
        reply_markup=new_user_menu(),
    )


@router.callback_query(F.data == "welcome_about")
async def welcome_about(callback: CallbackQuery):
    await callback.answer()
    await callback.message.answer(
        "<b>🦉 О Совёнке</b>\n\n"
        "Меня зовут Криш. Я ИИ-компаньон, созданный для спокойного общения "
        "и размышлений о своих чувствах.\n\n"
        "В моей компании можно начать с простого знакомства, а если возникнут "
        "вопросы о приложении — нажми «Поддержка».\n\n"
        "Я искусственный интеллект и не заменяю профессионального психолога.",
        parse_mode="HTML",
        reply_markup=new_user_menu(),
    )
