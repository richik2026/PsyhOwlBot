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
            ["🪶 О Совёнке", "💬 Поддержка"],
        ])
        self.assertEqual(rows[0][0].web_app.url, MINIAPP_URL)
        self.assertEqual(rows[0][0].style, "primary")
        self.assertEqual(rows[1][0].callback_data, "welcome_about")
        self.assertEqual(rows[1][1].callback_data, "support")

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
            patch.object(start, "get_or_create_user", new=AsyncMock(return_value=(SimpleNamespace(id=1, welcome_seconds=1500), created))),
            patch.object(start, "get_subscription", new=AsyncMock(return_value=subscription)),
            patch.object(start, "packages_for", new=AsyncMock(return_value=[])),
            patch.object(start, "day_for", new=AsyncMock(return_value=None)),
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

    async def test_subscribers_have_real_balance_and_new_banner(self):
        for subscription, left in [(self.subscription(used_seconds=1200), "40 мин"), (self.subscription(used_seconds=3600), "0 мин")]:
            message = await self.invoke_start(created=False, subscription=subscription)
            message.answer.assert_not_awaited()
            message.answer_photo.assert_awaited_once()
            kwargs = message.answer_photo.call_args.kwargs
            self.assertIn("С возвращением!", kwargs["caption"])
            self.assertIn("Совёнок Plus", kwargs["caption"])
            self.assertIn(left + " из 60 мин", kwargs["caption"])
            self.assertIn("25 мин", kwargs["caption"])
            self.assertNotIn("не заменя", kwargs["caption"])
            self.assertEqual(str(message.answer_photo.call_args.args[0].path), start.SUBSCRIBER_WELCOME_IMAGE)
            from app.bot.keyboards.main import main_menu
            self.assertEqual(kwargs["reply_markup"], main_menu(has_subscription=True))

    async def test_all_roles_and_subscription_states_share_regular_keyboard(self):
        for role in (None, "ADMIN", "SUPER_ADMIN"):
            for subscribed in (False, True):
                with self.subTest(role=role, subscribed=subscribed):
                    admin = SimpleNamespace(is_active=True, role=role) if role else None
                    subscription = self.subscription() if subscribed else None
                    message = await self.invoke_start(created=False, admin=admin, subscription=subscription)
                    kwargs = message.answer_photo.call_args.kwargs
                    self.assertEqual(kwargs["reply_markup"], new_user_menu())
                    if subscribed:
                        self.assertIn("С возвращением!", kwargs["caption"])
                    else:
                        self.assertEqual(kwargs["caption"], start.NEW_USER_WELCOME)

    async def test_information_callbacks_answer(self):
        callback = SimpleNamespace(answer=AsyncMock(), message=SimpleNamespace(answer=AsyncMock(), answer_photo=AsyncMock()))
        await start.welcome_about(callback)
        callback.answer.assert_awaited_once()
        callback.message.answer_photo.assert_awaited_once()
        photo = callback.message.answer_photo.await_args.args[0]
        self.assertEqual(photo.path, start.ABOUT_IMAGE)
        self.assertTrue(start.ABOUT_IMAGE.is_file())
        callback.message.answer.assert_awaited_once_with(
            start.ABOUT_OWL, parse_mode="HTML", reply_markup=new_user_menu())
        self.assertTrue(start.ABOUT_OWL.startswith("<b>🦉 Криш - персональный психологический собеседник"))
        self.assertEqual(start.ABOUT_OWL.count("🎓"), 5)
        self.assertEqual(start.ABOUT_OWL.count("▫️"), 4)
        self.assertTrue(start.ABOUT_OWL.endswith("кому-либо🫶"))
        self.assertEqual(start.ABOUT_OWL.count("<b>"), 10)
        self.assertLessEqual(len(start.ABOUT_OWL), 4096)

    async def test_about_text_survives_banner_failure(self):
        message = SimpleNamespace(answer=AsyncMock(), answer_photo=AsyncMock(side_effect=OSError))
        await start.welcome_about(SimpleNamespace(answer=AsyncMock(), message=message))
        message.answer.assert_awaited_once_with(
            start.ABOUT_OWL, parse_mode="HTML", reply_markup=new_user_menu())
