from aiogram import Router, F
from aiogram.types import InlineKeyboardMarkup, Message
from app.bot.keyboards.main import purchase_button
from app.payments.tribute.config import checkout_enabled

router = Router()

@router.message(F.text == "💳 Подписка")
async def subscription_handler(message: Message) -> None:
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[purchase_button("🤍 Оформить подписку")]])
    await message.answer(
        "Совёнок Plus — 60 часов голосового общения в месяц."
        + (" Оплата временно недоступна." if not checkout_enabled() else ""),
        reply_markup=keyboard,
    )
