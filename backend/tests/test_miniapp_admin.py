import hashlib
import hmac
import json
import os
import unittest
from unittest.mock import AsyncMock, patch
from urllib.parse import urlencode

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/test")

from fastapi import HTTPException, Response

from app.api import miniapp_admin as api
from app.bot.keyboards.main import main_menu

TOKEN = "synthetic-test-token"
NOW = 1800000000


def signed(uid=12345, when=NOW, token=TOKEN):
    data = {"auth_date": str(when), "user": json.dumps({"id": uid}), "query_id": "test"}
    check = "\n".join(f"{key}={value}" for key, value in sorted(data.items()))
    secret = hmac.new(b"WebAppData", token.encode(), hashlib.sha256).digest()
    data["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(data)


class SignatureTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(api.verified_user_id(signed(), TOKEN, NOW), 12345)

    def test_tampered(self):
        with self.assertRaises(HTTPException) as ctx:
            api.verified_user_id(signed().replace("12345", "54321"), TOKEN, NOW)
        self.assertEqual(ctx.exception.status_code, 401)

    def test_expired_future_wrong_token_duplicate(self):
        for value in (signed(when=NOW-3601), signed(when=NOW+31),
                      signed(token="wrong"), signed()+"&auth_date=123"):
            with self.subTest(value=value), self.assertRaises(HTTPException):
                api.verified_user_id(value, TOKEN, NOW)

    def test_invalid_ids(self):
        for value in (True, 0, -1, 2**52):
            with self.subTest(value=value), self.assertRaises(HTTPException):
                api.verified_user_id(signed(uid=value), TOKEN, NOW)

    def test_menu_links(self):
        expected = main_menu().model_dump()
        for admin, subscriber in ((False, False), (False, True), (True, False), (True, True)):
            with self.subTest(admin=admin, subscriber=subscriber):
                menu = main_menu(admin, subscriber)
                self.assertEqual(menu.model_dump(), expected)
                buttons = [button for row in menu.inline_keyboard for button in row]
                links = [button.web_app.url for button in buttons if button.web_app]
                self.assertEqual(len(links), 1)
                self.assertIn("richik2026.github.io/PsyhOwlBot/", links[0])
                self.assertNotIn("screen=admin", links[0])
                self.assertNotIn("admin_panel", [button.callback_data for button in buttons])


class PermissionsTests(unittest.IsolatedAsyncioTestCase):
    async def test_nonowner_cannot_appoint(self):
        with patch.object(api, "actor_id", return_value=12345):
            with self.assertRaises(HTTPException) as ctx:
                await api.add_admin(api.AddRequest(init_data="test", telegram_id="98765"), Response())
            self.assertEqual(ctx.exception.status_code, 403)

    async def test_invalid_target_rejected_before_db(self):
        with patch.object(api, "actor_id", return_value=api.MAIN_ADMIN_TELEGRAM_ID):
            for target in ("abc", "0", str(api.MAIN_ADMIN_TELEGRAM_ID), str(2**52)):
                with self.subTest(target=target), self.assertRaises(HTTPException) as ctx:
                    await api.add_admin(api.AddRequest(init_data="test", telegram_id=target), Response())
                self.assertEqual(ctx.exception.status_code, 422)

    async def test_inactive_admin_denied(self):
        from types import SimpleNamespace
        with patch.object(api, "get_admin_by_telegram_id", new=AsyncMock(return_value=SimpleNamespace(is_active=False, role="ADMIN"))):
            self.assertIsNone(await api.find_admin(AsyncMock(), 12345))

    async def test_support_role_denied(self):
        from types import SimpleNamespace
        with patch.object(api, "get_admin_by_telegram_id", new=AsyncMock(return_value=SimpleNamespace(is_active=True, role="SUPPORT"))):
            self.assertIsNone(await api.find_admin(AsyncMock(), 12345))
