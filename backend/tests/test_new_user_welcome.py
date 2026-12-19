import os
import unittest
from datetime import timedelta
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

    async def invoke_start(self, *, created, admin=None, subscription=None):
        message = SimpleNamespace(
            text="/start",
            from_user=SimpleNamespace(id=123, username="test", first_name="Тест"),
            answer=AsyncMock(),
            answer_photo=AsyncMock(),
        )
        session = AsyncMock()
        with (
            patch.object(start, "resolve_referrer_admin_id", new=AsyncMock(return_value=None)),
            patch.object(start, "ensure_whitelist_admin", new=AsyncMock(return_value=admin)),
            patch.object(start, "get_or_create_user", new=AsyncMock(return_value=(SimpleNamespace(id=1), created))),
            patch.object(start, "get_subscription", new=AsyncMock(return_value=subscription)),
        ):
            await start.start_handler(message, session)
        session.commit.assert_awaited_once()
        return message

    def subscription(self, *, days=30, used_seconds=0):
        return SimpleNamespace(
            active_until=start.datetime.utcnow() + timedelta(days=days),
            total_seconds=3600,
            used_seconds=used_seconds,
        )

    async def test_regular_users_without_active_access_get_new_photo_and_caption(self):
        for created, subscription in [
            (True, None),
            (False, None),
            (False, self.subscription(days=-1)),
            (False, self.subscription(used_seconds=3600)),
        ]:
            with self.subTest(created=created, subscription=subscription):
                message = await self.invoke_start(created=created, subscription=subscription)
                message.answer.assert_not_awaited()
                message.answer_photo.assert_awaited_once()
                self.assertEqual(str(message.answer_photo.call_args.args[0].path), start.UNSUBSCRIBED_WELCOME_IMAGE)
                self.assertEqual(message.answer_photo.call_args.kwargs["caption"], start.NEW_USER_WELCOME)
                self.assertEqual(message.answer_photo.call_args.kwargs["parse_mode"], "HTML")
                self.assertEqual(
                    message.answer_photo.call_args.kwargs["reply_markup"].inline_keyboard[0][0].text,
                    "🦉 Поговорить с Совёнком",
                )

    async def test_active_subscribers_and_admins_keep_old_welcome(self):
        for created, admin, subscription in [
            (False, None, self.subscription()),
            (True, None, self.subscription()),
            (False, SimpleNamespace(is_active=True, role="ADMIN"), None),
            (True, SimpleNamespace(is_active=True, role="SUPER_ADMIN"), None),
        ]:
            with self.subTest(created=created, admin=admin, subscription=subscription):
                message = await self.invoke_start(
                    created=created, admin=admin, subscription=subscription
                )
                message.answer.assert_not_awaited()
                message.answer_photo.assert_awaited_once()
                self.assertIn("Подписка", message.answer_photo.call_args.kwargs["caption"])
                self.assertEqual(str(message.answer_photo.call_args.args[0].path), start.WELCOME_IMAGE)

    async def test_information_callbacks_answer(self):
        for handler in (start.welcome_help, start.welcome_about):
            with self.subTest(handler=handler.__name__):
                callback = SimpleNamespace(answer=AsyncMock(), message=SimpleNamespace(answer=AsyncMock()))
                await handler(callback)
                callback.answer.assert_awaited_once()
                callback.message.answer.assert_awaited_once()
