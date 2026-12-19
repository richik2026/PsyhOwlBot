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
    keyboard = InlineKeyboardMarkup(inline_keyboard=[[purchase_button("🤍 Оформить подписку")]])
    await message.answer(
        "Выбери удобный тариф Совёнка: Знакомство, Plus или Premium."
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
        "Знакомство: 25 минут на 7 дней. Plus: 3 600 минут на 30 дней. "
        "Premium: 3 периода по 3 600 минут на 30 дней, всего 10 800 минут на 90 дней.\n"
        "Plus и Premium: максимум 120 минут разговоров в сутки, новый день по Москве. "
        "Новый оплаченный пакет действует с момента подтверждения платежа; "
        "остатки не переходят в следующий период. Покупки разовые, автопродления нет. "
        "Подарочные минуты отдельные. Оплата — через Tribute в Telegram. "
        "Цена в Stars отображается перед подтверждением платежа. "
        "При проблеме с оплатой или возвратом напиши /paysupport."
    )
