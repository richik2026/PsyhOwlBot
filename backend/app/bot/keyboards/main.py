from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup, WebAppInfo
from app.payments.tribute.config import TRIBUTE_URL, checkout_enabled

MINIAPP_URL = "https://richik2026.github.io/PsyhOwlBot/?v=17"

SUBSCRIPTION_URL = TRIBUTE_URL

def purchase_button(text):
    # Always open the plan selection, never an old subscription/channel or web checkout.
    return InlineKeyboardButton(text=text, web_app=WebAppInfo(url=MINIAPP_URL + "&screen=plus"))


def main_menu(is_admin: bool = False, has_subscription: bool = False) -> InlineKeyboardMarkup:
    # The legacy arguments remain compatible; every account gets the same menu.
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


def new_user_menu() -> InlineKeyboardMarkup:
    return main_menu()
