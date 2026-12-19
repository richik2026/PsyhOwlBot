"""Admin statistics and first-touch referral regression tests with synthetic accounts."""
import os
import unittest
from datetime import datetime, timedelta
from decimal import Decimal
from uuid import uuid4

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/test")

from app.admins.user_stats import financial_summary, pricing
from unittest.mock import patch


class FinancialTests(unittest.TestCase):
    def test_financial_estimate_and_currency(self):
        self.assertEqual(financial_summary(600, {"RUB":Decimal(399)}, Decimal(6), Decimal(10)),
            {"voice_cost_rub":"60.00", "estimated_margin_rub":"299.10", "payments":[{"currency":"RUB","amount":"399.00"}]})
        self.assertEqual(financial_summary(1500, {}, Decimal(6), Decimal(10))["estimated_margin_rub"], "-150.00")
        self.assertIsNone(financial_summary(60, {"USD":Decimal(10)}, Decimal(6), Decimal(10))["estimated_margin_rub"])

    def test_rates_and_invalid_settings(self):
        with patch.dict(os.environ, {"OPENAI_REALTIME_MODEL":"gpt-realtime-mini",
                "ADMIN_VOICE_RUB_PER_MIN":"NaN", "ADMIN_PAYMENT_FEE_PERCENT":"120"}):
            self.assertEqual(pricing(), (Decimal("2.5"), Decimal("10")))


@unittest.skipUnless(os.getenv("RUN_DB_TESTS")=="1","Requires isolated migrated PostgreSQL")
class AdminReferralTests(unittest.IsolatedAsyncioTestCase):
    async def test_referrals_stats_visibility_and_auth(self):
        from app.database.engine import engine
        from app.database.session import AsyncSessionLocal
        import app.database.models
        from app.admins.models import Admin
        from app.admins.service import MAIN_ADMIN_TELEGRAM_ID
        from app.referrals.service import get_or_create_admin_referral, resolve_referrer_admin_id
        from app.users.service import get_or_create_user
        from app.miniapp.models import VoiceCall
        from app.sales.models import Sale
        from app.subscriptions.models import Subscription
        from app.api import miniapp_admin as api
        from test_miniapp_production import signed, TOKEN
        from fastapi import HTTPException, Response

        self.addAsyncCleanup(engine.dispose)
        uid=20_000_000_000+uuid4().int%90_000_000_000
        prefix="test_"+uuid4().hex[:12]
        now=datetime.utcnow()
        with patch.dict(os.environ, {"BOT_TOKEN":TOKEN,"ADMIN_VOICE_RUB_PER_MIN":"6","ADMIN_PAYMENT_FEE_PERCENT":"10"}):
            async with AsyncSessionLocal() as db:
                a=Admin(telegram_id=uid,role="ADMIN",is_active=True)
                b=Admin(telegram_id=uid+1,role="ADMIN",is_active=True)
                db.add_all([a,b])
                await db.flush()
                first=await get_or_create_admin_referral(db,a)
                second=await get_or_create_admin_referral(db,b)
                self.assertEqual((await get_or_create_admin_referral(db,a)).code,first.code)
                self.assertNotEqual(first.code,second.code)
                self.assertIsNone(await resolve_referrer_admin_id(db,first.code,uid))
                self.assertIsNone(await resolve_referrer_admin_id(db,None,uid+2))
                self.assertIsNone(await resolve_referrer_admin_id(db,"adm_unknown_invalid",uid+2))
                ref=await resolve_referrer_admin_id(db,first.code,uid+2)
                self.assertEqual(ref,a.id)
                await get_or_create_user(db,telegram_id=uid,username="admin_"+prefix,first_name="Администратор")
                user,_=await get_or_create_user(db,telegram_id=uid+2,username=prefix+"_referred",first_name="Приглашённый",referrer_admin_id=ref)
                organic,_=await get_or_create_user(db,telegram_id=uid+3,username=prefix+"_organic",first_name="Органический")
                self.assertIsNone(organic.referrer_admin_id)
                user,_=await get_or_create_user(db,telegram_id=uid+2,referrer_admin_id=b.id)
                organic,_=await get_or_create_user(db,telegram_id=uid+3,referrer_admin_id=a.id)
                self.assertEqual(user.referrer_admin_id,a.id)
                self.assertIsNone(organic.referrer_admin_id)
                user.welcome_seconds=0
                db.add_all([Subscription(user_id=user.id,total_seconds=3600,used_seconds=600,active_until=now+timedelta(days=30)),
                    Sale(user_id=user.id,admin_id=a.id,amount=399,currency="RUB"),
                    VoiceCall(id=str(uuid4()),user_id=user.id,started_at=now,seconds=600,lease_until=now,ended_at=now)])
                code=first.code
                await db.commit()
            async def dashboard(user_id):
                return await api.dashboard(api.AuthRequest(init_data=signed(user_id)),Response())
            d=await dashboard(uid)
            self.assertTrue(d["referral_url"].endswith("?start="+code))
            self.assertEqual((await dashboard(uid))["referral_url"],d["referral_url"])
            self.assertNotEqual((await dashboard(uid+1))["referral_url"],d["referral_url"])
            async def users(user_id):
                return await api.users(api.StatsRequest(init_data=signed(user_id),q=prefix,limit=25),Response())
            own=await users(uid)
            self.assertEqual(own["scope"],"referrals")
            self.assertEqual(own["total"],1)
            item=own["users"][0]
            self.assertEqual(item["paid_remaining_seconds"],3000)
            self.assertEqual(item["paid_used_seconds"],600)
            self.assertEqual(item["estimated_margin_rub"],"299.10")
            self.assertEqual(item["referrer"]["telegram_id"],str(uid))
            self.assertEqual((await users(uid+1))["total"],0)
            all_users=await users(MAIN_ADMIN_TELEGRAM_ID)
            self.assertEqual(all_users["scope"],"all")
            organic=next(u for u in all_users["users"] if u["telegram_id"]==str(uid+3))
            self.assertIsNone(organic["referrer"])
            with self.assertRaises(HTTPException) as ctx:
                await users(uid+3)
            self.assertEqual(ctx.exception.status_code,403)
