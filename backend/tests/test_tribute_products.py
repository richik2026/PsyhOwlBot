"""No real network, money, or user accounts are used by these tests."""
import hashlib
import hmac
import json
import os
import unittest
from datetime import datetime,timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock,patch
from uuid import uuid4

os.environ.setdefault("DATABASE_URL","postgresql+asyncpg://test:test@localhost/test")
from app.payments.tribute.catalog import PLANS,verified_products,checkout_urls,audit_products
from app.api import tribute
from app.miniapp.entitlements import balances
from app.miniapp.voice_ledger import claim,reserve,finish

def raw(plan,index):
    return {"id":index,"type":"digital","status":"approved","currency":"RUB",
        "amount":plan.rub_kopecks,"starsAmountEnabled":True,"starsAmount":1234,
        "link":"https://t.me/tribute/app?startapp=p"+plan.link_code,
        "webLink":"https://web.tribute.tg/p/"+plan.link_code,
        "description":"180 часов" if plan.code=="premium" else ""}
ROWS=[raw(p,i+101) for i,p in enumerate(PLANS[k] for k in ("intro","plus","premium"))]
CATALOG=verified_products(ROWS)

class CatalogTests(unittest.IsolatedAsyncioTestCase):
    async def test_approval_and_sales_are_independent(self):
        from app.payments.tribute import catalog as module
        row = raw(PLANS["hour1"],195699)
        for changes in ({"starsAmountEnabled":False},{"starsAmount":None},{"starsAmount":0}):
            self.assertEqual(verified_products([{**row, **changes}]),{})
        with patch.dict(os.environ, {"TRIBUTE_DIGITAL_CHECKOUT_ENABLED":"false",
                "TRIBUTE_TEST_CHECKOUT":"false","TRIBUTE_API_KEY":"fake"},clear=True), patch.object(
                module, "catalog", new=AsyncMock(return_value=verified_products([row]))) as fetch:
            self.assertEqual(await checkout_urls(),{})
            state=await module.merchant_status()
            fetch.assert_awaited_once_with(refresh=True)
            self.assertFalse(state["live"])
            self.assertEqual(len(state["products"]),5)
            os.environ["TRIBUTE_DIGITAL_CHECKOUT_ENABLED"]=" True "
            self.assertEqual(await checkout_urls(),{"hour1":"https://t.me/tribute/app?startapp=pOUr"})

    async def test_published_time_pack_links(self):
        expected = [("OUr",1,990), ("OUs",4,3290), ("OUu",12,8990),
                    ("OUv",24,15990), ("OUw",36,21990)]
        rows = []
        for i,(code,hours,price) in enumerate(expected,201):
            plan = PLANS[f"hour{hours}"]
            self.assertEqual(plan.days, 30 if hours in (1, 4) else 0)
            self.assertEqual((plan.link_code,plan.seconds,plan.rub_kopecks),
                             (code,hours*3600,price*100))
            rows.append(raw(plan,i))
        with patch.dict(os.environ, {"TRIBUTE_DIGITAL_CHECKOUT_ENABLED":"true"}, clear=True):
            products = verified_products(ROWS + rows)
            with patch("app.payments.tribute.catalog.catalog",new=AsyncMock(return_value=products)):
                self.assertEqual(await checkout_urls(), {
                    f"hour{hours}":"https://t.me/tribute/app?startapp=p"+code
                    for code,hours,_ in expected})
            for row in rows:
                for change in ({"amount":1},{"status":"pending"},{"starsAmountEnabled":False},
                               {"link":rows[1 if row==rows[0] else 0]["link"]}):
                    self.assertFalse(verified_products([dict(row,**change)]))

    async def test_exact_links_and_closed_checkout(self):
        self.assertEqual(len(CATALOG),3)
        bad=dict(ROWS[2],description="Доступно 200 часов")
        self.assertNotIn("premium",verified_products([bad]))
        self.assertEqual(verified_products([dict(ROWS[0],amount=1)]),{})
        self.assertEqual(verified_products([dict(ROWS[0],starsAmountEnabled=False)]),{})
        self.assertEqual(verified_products([dict(ROWS[0],link="https://invalid.example")]),{})
        with patch.dict(os.environ,{"TRIBUTE_DIGITAL_CHECKOUT_ENABLED":"false","TRIBUTE_TEST_CHECKOUT":"true","TRIBUTE_PREMIUM_ENABLED":"false"}),patch("app.payments.tribute.catalog.catalog",new=AsyncMock(return_value=CATALOG)):
            self.assertEqual(await checkout_urls(False),{})
            self.assertEqual(await checkout_urls(True),{"intro":"https://t.me/tribute/app?startapp=pOJY"})
        with patch.dict(os.environ,{"TRIBUTE_DIGITAL_CHECKOUT_ENABLED":"true","TRIBUTE_PREMIUM_ENABLED":"true"}),patch("app.payments.tribute.catalog.catalog",new=AsyncMock(return_value=CATALOG)):
            self.assertEqual(len(await checkout_urls(False)),3)

    def test_diagnostics_and_unconfirmed_catalog(self):
        bad=dict(ROWS[0],starsAmountEnabled=False,amount=123)
        products,reports,count=audit_products([bad,dict(ROWS[1],status="pending"),ROWS[2]])
        self.assertEqual(count,3)
        self.assertEqual(set(products),{"premium"})
        self.assertIn("Цена API",reports["intro"]["reason"])
        self.assertIn("false",reports["intro"]["checks"][0])
        self.assertIn("pending",reports["plus"]["reason"])
        _,reports,count=audit_products([])
        self.assertEqual(count,0)
        self.assertIn("OJY",reports["intro"]["reason"])
        wrong=dict(ROWS[0],webLink="https://web.tribute.tg/p/NEW",link="https://t.me/tribute/app?startapp=pNEW")
        _,reports,_=audit_products([wrong])
        self.assertIn("NEW",reports["intro"]["checks"][0])

    async def test_switch_to_five_time_packs(self):
        from app.payments.tribute.catalog import PACKS
        self.assertEqual(set(PACKS), {"hour1","hour4","hour12","hour24","hour36"})
        products={**CATALOG,"hour1":{"url":"new"}}
        with patch.dict(os.environ,{"TRIBUTE_DIGITAL_CHECKOUT_ENABLED":"true"}),patch("app.payments.tribute.catalog.catalog",new=AsyncMock(return_value=products)):
            self.assertEqual(await checkout_urls(False),{"hour1":"new"})

    def test_quota_future_periods_without_daily_limit(self):
        now=datetime.utcnow()
        p=lambda start,end:SimpleNamespace(plan="premium",starts_at=now+timedelta(days=start),ends_at=now+timedelta(days=end),total_seconds=216000,used_seconds=0)
        data=balances(SimpleNamespace(welcome_seconds=1500),None,now,[p(-1,29),p(29,59),p(59,89)],7200)
        self.assertEqual(data["paid_seconds"],216000)
        self.assertEqual(data["future_paid_seconds"],432000)
        self.assertEqual(data["call_available_seconds"],217500)
        self.assertEqual(data["remaining_seconds"],217500)

@unittest.skipUnless(os.getenv("RUN_DB_TESTS")=="1","Requires isolated migrated PostgreSQL")
class PaymentTests(unittest.IsolatedAsyncioTestCase):
    async def test_digital_payment_idempotency_daily_and_refund(self):
        from fastapi import HTTPException, Response
        import httpx
        from sqlalchemy import select
        from admin_api import app
        from app.database.engine import engine
        from app.database.session import AsyncSessionLocal
        from app.users.service import get_user_by_telegram_id
        from app.api import miniapp_user
        from app.payments.tribute.models import PaidPackage,VoiceDay
        from app.miniapp.entitlements import moscow_day
        from app.sales.models import Sale
        from test_miniapp_production import signed,TOKEN
        self.addAsyncCleanup(engine.dispose)
        uid=120000000000+uuid4().int%1000000000
        purchase=uuid4().int%1000000000+1000000000
        secret="synthetic-tribute-key"
        def event(name,product,amount,pid):
            return {"name":name,"payload":{"telegram_user_id":uid,"product_id":product,
                "purchase_id":pid,"amount":amount,"currency":"rub"}}
        with patch.dict(os.environ,{"BOT_TOKEN":TOKEN,"TRIBUTE_API_KEY":secret,
              "TRIBUTE_PREMIUM_ENABLED":"true","TRIBUTE_DIGITAL_CHECKOUT_ENABLED":"false","TRIBUTE_TEST_CHECKOUT":"false"}),patch.object(tribute,"catalog",new=AsyncMock(return_value=CATALOG)):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as client:
                async def post(e,valid=True):
                    body=json.dumps(e).encode()
                    signature=hmac.new(secret.encode(),body,hashlib.sha256).hexdigest() if valid else "wrong"
                    return await client.post("/tribute/webhook",content=body,headers={"trbt-signature":signature})
                auth=miniapp_user.CalendarRequest(init_data=signed(uid),timezone="Europe/Moscow")
                async def profile():
                    return await miniapp_user.profile(auth,Response())
                e=event("new_digital_product",103,1299000,purchase)
                self.assertEqual((await post(e,False)).status_code,403)
                self.assertEqual((await post(event("new_digital_product",103,1,purchase))).status_code,422)
                self.assertEqual((await post(e)).json()["status"],"ok")
                self.assertEqual((await post(e)).json()["status"],"already_processed")
                p=await profile()
                self.assertEqual(p["paid_seconds"],216000)
                self.assertEqual(p["future_paid_seconds"],432000)
                self.assertEqual(p["call_available_seconds"],216600)
                async with AsyncSessionLocal() as db:
                    u=await get_user_by_telegram_id(db,uid)
                    user_id=u.id
                    self.assertIsNone(u.referrer_admin_id)
                    u.welcome_seconds=0
                    db.add(VoiceDay(user_id=user_id,day=moscow_day(datetime.utcnow()),seconds=7195))
                    await db.commit()
                call=await claim(user_id)
                first=await reserve(user_id,call)
                self.assertEqual(first[:2],(0,10))
                self.assertEqual((await reserve(user_id,call))[:2],(0,10))
                await finish(user_id,call)
                refund=event("digital_product_refunded",103,1299000,purchase)
                self.assertEqual((await post(refund)).json()["status"],"refunded")
                self.assertEqual((await post(refund)).json()["status"],"already_processed")
                self.assertFalse((await profile())["has_subscription"])
                self.assertEqual((await post(e)).json()["status"],"already_processed")
                # Refund arriving ahead of a purchase never grants access later.
                other=purchase+1
                self.assertEqual((await post(event("digital_product_refunded",101,39900,other))).json()["status"],"refunded")
                self.assertEqual((await post(event("new_digital_product",101,39900,other))).json()["status"],"already_processed")
                self.assertEqual((await profile())["paid_seconds"],0)
                # Independent new intro grants 25 minutes, even after a Premium refund.
                self.assertEqual((await post(event("new_digital_product",101,39900,other+1))).json()["status"],"ok")
                self.assertEqual((await profile())["paid_seconds"],1500)
                async with AsyncSessionLocal() as db:
                    sales=(await db.scalars(select(Sale).where(Sale.user_id==user_id))).all()
                    self.assertEqual(sum(s.amount for s in sales),399)
                    packages=(await db.scalars(select(PaidPackage).where(PaidPackage.user_id==user_id))).all()
                    self.assertEqual(len(packages),4)

                # One payment per time pack. Duplicate delivery and refund
                # only affect the corresponding purchased seconds.
                from app.payments.tribute.catalog import PACKS
                from dataclasses import replace
                rows=[raw(replace(PLANS[k],link_code=k), i) for i,k in enumerate(PACKS,201)]
                with patch.dict(os.environ, {"TRIBUTE_PRODUCT_"+k.upper():k for k in PACKS}):
                    products=verified_products(rows)
                self.assertEqual(set(products),set(PACKS))
                with patch.object(tribute,"catalog",new=AsyncMock(return_value=products)):
                    for i,k in enumerate(PACKS,201):
                        order=event("new_digital_product",i,PLANS[k].rub_kopecks,purchase+i)
                        self.assertEqual((await post(order)).json()["status"],"ok")
                        self.assertEqual((await post(order)).json()["status"],"already_processed")
                    data=await profile()
                    self.assertEqual(data["chat_remaining"],3+5+77*12)
                    self.assertEqual(data["permanent_seconds"],72*3600)
                    self.assertTrue(data["next_expiry_at"])
                    from app.miniapp.entitlements import packages_for, balances
                    from app.miniapp import chat_quota
                    async with AsyncSessionLocal() as db:
                        user = await get_user_by_telegram_id(db,uid)
                        packs = await packages_for(db,user_id)
                        for p in packs:
                            if p.plan in ("hour1","hour4"):
                                self.assertEqual(p.ends_at-p.starts_at, timedelta(days=30))
                            elif p.plan in PACKS:
                                self.assertIsNone(p.ends_at)
                        deadline = max(p.ends_at for p in packs if p.plan in ("hour1","hour4"))
                        active = await packages_for(db,user_id,deadline)
                        quota = balances(user,None,deadline,active)
                        self.assertEqual(quota["paid_seconds"],72*3600)
                        self.assertIsNone(quota["next_expiry_at"])
                        replies = await chat_quota.wallets(db,user,None,active,deadline)
                        self.assertEqual(chat_quota.remaining(replies),3+77*12)
                    self.assertIsNone(data["active_until"])
                    self.assertEqual(data["call_available_seconds"],77*3600+1500)
                    self.assertEqual((await post(event("digital_product_refunded",203,899000,purchase+203))).json()["status"],"refunded")
                    self.assertEqual((await profile())["permanent_seconds"],60*3600)
                    self.assertEqual((await profile())["chat_remaining"],3+5+65*12)
