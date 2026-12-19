import os
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/test")

from app.bot.handlers import start
from app.bot.keyboards.main import MINIAPP_URL, new_user_menu


class WelcomeTests(unittest.IsolatedAsyncioTestCase):
    def test_keyboard_layout_and_actions(self):
        rows = new_user_menu().inline_keyboard
        self.assertEqual([[b.text for b in row] for row in rows], [
            ["🦉 Поговорить с Совёнком"],
            ["✨ Как я могу помочь?"],
            ["О Совёнке", "Поддержка"],
        ])
        self.assertEqual(rows[0][0].web_app.url, MINIAPP_URL)
        self.assertEqual(rows[0][0].style, "primary")
        self.assertEqual(rows[1][0].callback_data, "welcome_help")
        self.assertEqual(rows[2][0].callback_data, "welcome_about")
        self.assertEqual(rows[2][1].callback_data, "support")

    async def invoke_start(self, *, created, admin=None, subscriber=False):
        message = SimpleNamespace(
            text="/start",
            from_user=SimpleNamespace(id=123, username="test", first_name="Тест"),
            answer=AsyncMock(),
            answer_photo=AsyncMock(),
        )
        session = AsyncMock()
        subscription = (
            SimpleNamespace(active_until=start.datetime(2030, 1, 1))
            if subscriber else None
        )
        with (
            patch.object(start, "resolve_referrer_admin_id", new=AsyncMock(return_value=None)),
            patch.object(start, "ensure_whitelist_admin", new=AsyncMock(return_value=admin)),
            patch.object(start, "get_or_create_user", new=AsyncMock(return_value=(SimpleNamespace(id=1), created))),
            patch.object(start, "get_subscription", new=AsyncMock(return_value=subscription)),
            patch.object(start, "has_active_access", return_value=subscriber),
            patch.object(start, "remaining_seconds", return_value=3600),
        ):
            await start.start_handler(message, session)
        session.commit.assert_awaited_once()
        return message

    async def test_only_new_regular_user_gets_text_without_photo(self):
        message = await self.invoke_start(created=True)
        message.answer.assert_awaited_once()
        message.answer_photo.assert_not_awaited()
        self.assertEqual(message.answer.call_args.args[0], start.NEW_USER_WELCOME)
        self.assertEqual(message.answer.call_args.kwargs["parse_mode"], "HTML")

    async def test_registered_users_and_admins_keep_old_welcome(self):
        for created, admin, subscriber in [
            (False, None, False),
            (False, None, True),
            (False, SimpleNamespace(is_active=True, role="ADMIN"), False),
            (True, SimpleNamespace(is_active=True, role="SUPER_ADMIN"), False),
        ]:
            with self.subTest(created=created, admin=admin, subscriber=subscriber):
                message = await self.invoke_start(created=created, admin=admin, subscriber=subscriber)
                message.answer.assert_not_awaited()
                message.answer_photo.assert_awaited_once()

    async def test_information_callbacks_answer(self):
        for handler in (start.welcome_help, start.welcome_about):
            with self.subTest(handler=handler.__name__):
                callback = SimpleNamespace(answer=AsyncMock(), message=SimpleNamespace(answer=AsyncMock()))
                await handler(callback)
                callback.answer.assert_awaited_once()
                callback.message.answer.assert_awaited_once()
