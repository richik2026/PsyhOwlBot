from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo

MINIAPP_URL = "https://richik2026.github.io/PsyhOwlBot/?v=06"

SUBSCRIPTION_URL = "https://t.me/tribute/app?startapp=s12Ac"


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
            [InlineKeyboardButton(text="🏆 Купить подписку", url=SUBSCRIPTION_URL)],
            [InlineKeyboardButton(text="💬 Чат с поддержкой", callback_data="support")],
            [InlineKeyboardButton(text="📕 Почему я круче психологов", callback_data="about_psychologists")],
        ]
    elif is_admin:
        buttons = [
            [InlineKeyboardButton(text="🦉 Открыть Совёнка", web_app=WebAppInfo(url=MINIAPP_URL))],
            [InlineKeyboardButton(text="💬 Чат с поддержкой", callback_data="support")],
            [InlineKeyboardButton(text="💳 Продлить подписку", url=SUBSCRIPTION_URL)],
            [InlineKeyboardButton(text="📕 Подробнее о нас", callback_data="about_project")],
            [InlineKeyboardButton(text="👑 Админ-панель Mini App", web_app=WebAppInfo(url=MINIAPP_URL + "&screen=admin"))],
            [InlineKeyboardButton(text="📊 Статистика в чате", callback_data="admin_panel")],
        ]
    else:
        buttons = [
            [InlineKeyboardButton(text="🦉 Открыть Совёнка", web_app=WebAppInfo(url=MINIAPP_URL))],
            [InlineKeyboardButton(text="💬 Чат с поддержкой", callback_data="support")],
            [InlineKeyboardButton(text="💳 Продлить подписку", url=SUBSCRIPTION_URL)],
            [InlineKeyboardButton(text="📕 Подробнее о нас", callback_data="about_project")],
        ]

    return InlineKeyboardMarkup(inline_keyboard=buttons)
