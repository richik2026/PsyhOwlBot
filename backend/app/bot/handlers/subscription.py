from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from app.bot.handlers.support import send_support_prompt
from aiogram.types import InlineKeyboardMarkup, Message
from app.bot.keyboards.main import purchase_button
import os

router = Router()

@router.message(F.text == "💳 Подписка")
async def subscription_handler(message: Message) -> None:
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[purchase_button("🤍 Выбрать пакет")]])
    await message.answer(
        "Выбери пакет на 1, 4, 12, 24 или 36 часов."
        + (" Оплата временно недоступна." if os.getenv("TRIBUTE_DIGITAL_CHECKOUT_ENABLED")!="true" else ""),
        reply_markup=keyboard,
    )

@router.message(Command("paysupport"))
async def payment_support(message: Message, state: FSMContext):
    await send_support_prompt(message,state)


@router.message(Command("terms"))
async def payment_terms(message: Message):
    await message.answer(
        "Условия доступа к Совёнку\n\n"
        "Новые пакеты на 1, 4, 12, 24 или 36 часов бессрочные. "
        "Время суммируется. Можно потратить весь остаток за один разговор или за несколько. "
        "Суточного лимита и автопродления нет. У старых покупок сохраняются сроки. "
        "Доплата до 4 часов добавляет 3 часа к балансу. "
        "Подарочные минуты отдельные. Оплата — через Tribute в Telegram. "
        "Цена в Stars отображается перед подтверждением платежа. "
        "При проблеме с оплатой или возвратом напиши /paysupport."
    )
