from aiogram import Router, F
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from app.bot.handlers.support import send_support_prompt
from aiogram.types import InlineKeyboardMarkup, Message
from app.bot.keyboards.main import purchase_button
from app.payments.tribute.catalog import digital_live

router = Router()

@router.message(F.text == "💳 Подписка")
async def subscription_handler(message: Message) -> None:
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[purchase_button("🤍 Выбрать пакет")]])
    await message.answer(
        "Выбери пакет на 1, 4, 12, 24 или 36 часов."
        + (" Оплата временно недоступна." if not digital_live() else ""),
        reply_markup=keyboard,
    )

@router.message(Command("paysupport"))
async def payment_support(message: Message, state: FSMContext):
    await send_support_prompt(message,state)


@router.message(Command("terms"))
async def payment_terms(message: Message):
    await message.answer(
        "Условия доступа к Совёнку\n\n"
        "Минуты новых пакетов «Знакомство» и «Поддержка» действуют 30 дней с начисления каждой покупки. Минуты пакетов «Гармония», «Равновесие» и «Без границ» не сгорают. "
        "Время суммируется. Можно потратить весь остаток за один разговор или за несколько. "
        "Суточного лимита и автопродления нет. У старых покупок сохраняются сроки. "
        "Подарочные минуты отдельные. Оплата — через Tribute в Telegram. "
        "Цена в Stars отображается перед подтверждением платежа. "
        "При проблеме с оплатой или возвратом напиши /paysupport."
    )
