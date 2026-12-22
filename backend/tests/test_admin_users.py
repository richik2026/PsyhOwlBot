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
            self.assertEqual(pricing(), (Decimal("6"), Decimal("10")))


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
            self.assertEqual(own["totals_scope"], "all")
            self.assertFalse(own["can_manage"])
            self.assertEqual(own["totals"], (await users(MAIN_ADMIN_TELEGRAM_ID))["totals"])
            item=own["users"][0]
            self.assertEqual(item["paid_remaining_seconds"],3000)
            self.assertEqual(item["paid_used_seconds"],600)
            self.assertEqual(item["estimated_margin_rub"],"299.10")
            self.assertEqual(item["referrer"]["telegram_id"],str(uid))
            self.assertEqual((await users(uid+1))["total"],0)
            async with AsyncSessionLocal() as db:
                db.add_all([Sale(user_id=user.id,amount=200,currency="rub"),
                            Sale(user_id=user.id,amount=-100,currency="RUB"),
                            VoiceCall(id=str(uuid4()),user_id=user.id,started_at=now,seconds=30,
                                      lease_until=now,ended_at=now)])
                await db.commit()
            filtered=await api.users(api.StatsRequest(init_data=signed(uid),q="nothing"+prefix), Response())
            self.assertEqual(filtered["total"],0)
            self.assertEqual(filtered["totals"], (await users(uid+1))["totals"])
            from app.admins.user_stats import business_totals
            from app.users.models import User
            async with AsyncSessionLocal() as db:
                t=await business_totals(db,[User.telegram_id == uid+2],Decimal(6),Decimal(10))
            self.assertEqual(t["currencies"],[dict(currency="RUB",gross="599.00",refunds="100.00",net="499.00")])
            self.assertEqual((t["payment_count"],t["payer_count"],t["refund_count"]),(2,1,1))
            self.assertEqual((t["call_count"],t["caller_count"],t["spoken_seconds"]),(2,1,630))
            self.assertEqual(t["estimated_margin_rub"],"386.10")
            self.assertEqual(t["estimated_fee_rub"],"49.90")
            async with AsyncSessionLocal() as db:
                db.add(Sale(user_id=user.id,amount=10,currency="XTR"))
                await db.commit()
            self.assertIsNone((await users(uid))["totals"]["estimated_margin_rub"])
            other=await users(uid+1)
            self.assertEqual(other["users"],[])
            self.assertFalse(other["can_manage"])
            all_users=await users(MAIN_ADMIN_TELEGRAM_ID)
            self.assertEqual(other["totals"],all_users["totals"])
            self.assertGreaterEqual(all_users["totals"]["user_count"],3)
            self.assertGreaterEqual(all_users["totals"]["spoken_seconds"],630)
            self.assertEqual(all_users["scope"],"all")
            organic=next(u for u in all_users["users"] if u["telegram_id"]==str(uid+3))
            self.assertIsNone(organic["referrer"])
            with self.assertRaises(HTTPException) as ctx:
                await users(uid+3)
            self.assertEqual(ctx.exception.status_code,403)


@unittest.skipUnless(os.getenv("RUN_DB_TESTS")=="1","Requires isolated migrated PostgreSQL")
class MinuteGrantTests(unittest.IsolatedAsyncioTestCase):
    async def test_owner_grants_and_admin_wallet(self):
        from fastapi import Response, HTTPException
        from app.api import miniapp_admin as api, miniapp_user as ui
        from app.database.engine import engine
        from app.database.session import AsyncSessionLocal
        from app.users.service import get_user_by_telegram_id
        from app.admins.service import MAIN_ADMIN_TELEGRAM_ID, deactivate_admin
        from app.miniapp.voice_ledger import claim, reserve, finish
        from test_miniapp_production import signed, TOKEN
        self.addAsyncCleanup(engine.dispose)
        uid=50000000000+uuid4().int%1000000000
        owner=signed(MAIN_ADMIN_TELEGRAM_ID)
        with patch.dict(os.environ, {"BOT_TOKEN":TOKEN}):
            async def profile():
                return await ui.profile(ui.CalendarRequest(init_data=signed(uid),timezone="UTC"),Response())
            async def grant(plan, key, actor=owner):
                return await api.grant_minutes(api.GrantRequest(init_data=actor,telegram_id=str(uid),
                    plan=plan,request_id=key),Response())
            self.assertEqual((await profile())["remaining_seconds"],600)
            async with AsyncSessionLocal() as db:
                u=await get_user_by_telegram_id(db,uid)
                user_id=u.id
                u.welcome_seconds=0
                await db.commit()
            for plan,actor,code in [("hour1",signed(uid),403),("plus",owner,422)]:
                with self.assertRaises(HTTPException) as exc:
                    await grant(plan,uuid4(),actor)
                self.assertEqual(exc.exception.status_code,code)
            for hours in (1,4,12,24,36):
                key=uuid4()
                result=await grant("hour"+str(hours),key)
                self.assertEqual(result["seconds"],hours*3600)
                self.assertTrue((await grant("hour"+str(hours),key))["already_granted"])
            with self.assertRaises(HTTPException) as exc:
                await grant("hour1",key)
            self.assertEqual(exc.exception.status_code,409)
            call=await claim(user_id)
            free,paid,source,_=await reserve(user_id,call)
            self.assertEqual((free,paid,source[0]),(0,10,"gift"))
            await finish(user_id,call,0,4,source)
            personal=77*3600-6
            self.assertEqual((await profile())["chat_remaining"],3+77*12)
            self.assertEqual((await profile())["remaining_seconds"],personal)
            add=api.AddRequest(init_data=owner,telegram_id=str(uid))
            await api.add_admin(add,Response())
            with self.assertRaises(HTTPException) as exc:
                await grant("hour1",uuid4(),signed(uid))
            self.assertEqual(exc.exception.status_code,403)
            cap=222222*60
            self.assertEqual((await profile())["remaining_seconds"],cap)
            call=await claim(user_id)
            free,paid,source,_=await reserve(user_id,call)
            self.assertEqual((free,paid,source[0]),(0,10,"admin"))
            await finish(user_id,call,0,3,source)
            stats=await api.users(api.StatsRequest(init_data=owner,q=str(uid)),Response())
            self.assertTrue(stats["can_manage"])
            row=next(r for r in stats["users"] if r["telegram_id"]==str(uid))
            self.assertTrue(row["is_admin"])
            self.assertEqual(row["remaining_seconds"],cap)
            self.assertEqual(row["gift_seconds"],personal)
            self.assertFalse(row["payments"])
            async with AsyncSessionLocal() as db:
                await deactivate_admin(db,actor_telegram_id=MAIN_ADMIN_TELEGRAM_ID,target_telegram_id=uid)
                await db.commit()
            self.assertEqual((await profile())["remaining_seconds"],personal)
            await api.add_admin(add,Response())
            self.assertEqual((await profile())["remaining_seconds"],cap)
            async with AsyncSessionLocal() as db:
                u=await get_user_by_telegram_id(db,uid)
                u.admin_used_seconds=cap
                await db.commit()
            self.assertTrue((await profile())["unlimited"])
            self.assertIsNone((await profile())["chat_remaining"])
            call=await claim(user_id)
            free,paid,source,_=await reserve(user_id,call)
            self.assertEqual((free,paid,source[0]),(0,10,"admin"))
            await finish(user_id,call)
