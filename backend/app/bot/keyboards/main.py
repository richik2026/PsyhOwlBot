from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from app.payments.tribute.config import TRIBUTE_URL, checkout_enabled

MINIAPP_URL = "https://richik2026.github.io/PsyhOwlBot/?v=09"

SUBSCRIPTION_URL = TRIBUTE_URL

def purchase_button(text):
    if checkout_enabled():
        return InlineKeyboardButton(text=text, url=SUBSCRIPTION_URL)
    return InlineKeyboardButton(text=text, web_app=WebAppInfo(url=MINIAPP_URL + "&screen=plus"))


def new_user_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(inline_keyboard=[
        [InlineKeyboardButton(
            text="🦉 Поговорить с Совёнком",
            web_app=WebAppInfo(url=MINIAPP_URL),
            style="primary",
        )],
        [InlineKeyboardButton(text="✨ Как я могу помочь?", callback_data="welcome_help")],
        [
            InlineKeyboardButton(text="О Совёнке", callback_data="welcome_about"),
            InlineKeyboardButton(text="Поддержка", callback_data="support"),
        ],
    ])


def main_menu(is_admin: bool = False, has_subscription: bool = False) -> InlineKeyboardMarkup:
    if not has_subscription and not is_admin:
        buttons = [
            [InlineKeyboardButton(text="🦉 Открыть Совёнка", web_app=WebAppInfo(url=MINIAPP_URL))],
            [purchase_button("🏆 Купить подписку")],
            [InlineKeyboardButton(text="💬 Чат с поддержкой", callback_data="support")],
            [InlineKeyboardButton(text="📕 Почему я круче психологов", callback_data="about_psychologists")],
        ]
    elif is_admin:
        buttons = [
            [InlineKeyboardButton(text="🦉 Открыть Совёнка", web_app=WebAppInfo(url=MINIAPP_URL))],
            [InlineKeyboardButton(text="💬 Чат с поддержкой", callback_data="support")],
            [purchase_button("💳 Продлить подписку")],
            [InlineKeyboardButton(text="📕 Подробнее о нас", callback_data="about_project")],
            [InlineKeyboardButton(text="👑 Админ-панель Mini App", web_app=WebAppInfo(url=MINIAPP_URL + "&screen=admin"))],
            [InlineKeyboardButton(text="📊 Статистика в чате", callback_data="admin_panel")],
        ]
    else:
        buttons = [
            [InlineKeyboardButton(text="🦉 Открыть Совёнка", web_app=WebAppInfo(url=MINIAPP_URL))],
            [InlineKeyboardButton(text="💬 Чат с поддержкой", callback_data="support")],
            [purchase_button("💳 Продлить подписку")],
            [InlineKeyboardButton(text="📕 Подробнее о нас", callback_data="about_project")],
        ]

    return InlineKeyboardMarkup(inline_keyboard=buttons)

