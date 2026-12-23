"""Integration with isolated PostgreSQL; no live Telegram, OpenAI or Tribute calls."""
import hashlib
import hmac
import json
import os
import time
import unittest
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from urllib.parse import urlencode

os.environ.setdefault("DATABASE_URL", "postgresql+asyncpg://test:test@localhost/test")
from fastapi import HTTPException, Response
from app.api import miniapp_user as api
from app.api.tribute import parse_purchase, verify_signature
from app.miniapp.access import balances
from app.miniapp.voice_ledger import allocation, claim, reserve, finish

TOKEN = "synthetic-ci-token"

def signed(uid):
    data = {"auth_date": str(int(time.time())), "user": json.dumps({"id":uid,"first_name":"Тест"})}
    check = "\n".join(f"{key}={value}" for key,value in sorted(data.items()))
    secret = hmac.new(b"WebAppData", TOKEN.encode(), hashlib.sha256).digest()
    data["hash"] = hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
    return urlencode(data)

class BalanceTests(unittest.TestCase):
    def test_trial_and_paid_separate(self):
        u=SimpleNamespace(welcome_seconds=1500)
        self.assertEqual(balances(u,None)["remaining_seconds"],1500)
        self.assertFalse(balances(u,None)["has_subscription"])
        s=SimpleNamespace(active_until=datetime.utcnow()+timedelta(days=30),total_seconds=216000,used_seconds=60)
        self.assertEqual(balances(u,s)["remaining_seconds"],217440)
        s.active_until=datetime.utcnow()-timedelta(seconds=1)
        self.assertEqual(balances(u,s)["remaining_seconds"],1500)
    def test_exact_limit(self):
        self.assertEqual(allocation(2,0,10),(2,0))
        self.assertEqual(allocation(7,22,10),(7,3))
        self.assertEqual(allocation(0,0,10),(0,0))
    def test_webhook_signed_and_scoped(self):
        body=b'{"test":1}'
        sig=hmac.new(b"secret",body,hashlib.sha256).hexdigest()
        self.assertTrue(verify_signature(body,sig,"secret"))
        self.assertFalse(verify_signature(body,None,"secret"))
        self.assertFalse(verify_signature(body,sig,""))
        self.assertFalse(verify_signature(body+b" ",sig,"secret"))
        e={"name":"new_subscription","payload":{"subscription_id":12,"period_id":34,
            "telegram_user_id":123,"amount":500000,"currency":"rub","expires_at":"2030-01-01T00:00:00Z"}}
        result=parse_purchase(e,"12","34")
        self.assertEqual(result[1],5000)
        self.assertIsNone(parse_purchase(e,"99","34"))
        e["name"]="renewed_subscription"
        self.assertEqual(parse_purchase(e,"12","34")[-1],result[-1])

@unittest.skipUnless(os.getenv("RUN_DB_TESTS")=="1","Requires isolated migrated PostgreSQL")
class DatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def test_date_only_matrix_and_old_charts(self):
        req = api.MatrixRequest(init_data=self.auth,day="2002-11-25")
        with self.assertRaises(HTTPException):
            await api.calculate_matrix(req, Response())
        await api.preferences(api.PrefRequest(init_data=self.auth,symbolic=True),Response())
        before = await self.profile()
        with self.assertRaises(HTTPException):
            await api.calculate_matrix(req.model_copy(update={"day":"2001-02-29"}),Response())
        data = (await api.calculate_matrix(req,Response()))["chart"]
        self.assertEqual(list(data),["matrix"])
        self.assertEqual(data["matrix"]["center"],8)
        after = await self.profile()
        self.assertNotIn(req.day,str(after["preferences"]))
        for key in ("remaining_seconds","chat_remaining"):
            self.assertEqual(before[key],after[key])
        self.assertEqual(after["preferences"]["chart"],data)
        old = SimpleNamespace(data=json.dumps({"chart":{"natal":{},"hd":{}},"birth":{"day":req.day}}))
        self.assertEqual(api.pref_data(old)["chart"]["matrix"],data["matrix"])
        with patch.dict(os.environ, {"OPENAI_API_KEY":"synthetic","OPENAI_CHAT_ENABLED":"true"}), patch.object(
            api,"ask_ai",new=AsyncMock(return_value="Разберём")) as ai:
            await api.chat(api.TextRequest(init_data=self.auth,text="Моя матрица"),Response())
            self.assertIn("Центр 8",ai.await_args.args[1])
            self.assertIn("Натальная карта и бодиграф не переданы",ai.await_args.args[1])
        await api.delete_chart(self.payload,Response())
        self.assertNotIn("chart",(await self.profile())["preferences"])

    async def test_saved_birth_is_personal_and_removable(self):
        await api.preferences(api.PrefRequest(init_data=self.auth,symbolic=True),Response())
        city = (await api.birth_cities(api.CityQuery(init_data=self.auth,query="Москва"), Response()))["cities"][0]
        request = api.ChartRequest(init_data=self.auth,day="1991-04-15",clock="10:34",remember=True,
                                   city_id=city["id"],city_name=city["name"],lat=city["lat"],lon=city["lon"],zone=city["zone"])
        await api.calculate_chart(request,Response())
        birth = (await self.profile())["preferences"]["birth"]
        self.assertEqual(birth["city"]["name"],"Москва")
        other = await api.profile(api.CalendarRequest(init_data=signed(self.uid+1)),Response())
        self.assertNotIn("birth",other["preferences"])
        await api.preferences(api.PrefRequest(init_data=self.auth,symbolic=False),Response())
        with patch.dict(os.environ, {"OPENAI_API_KEY":"synthetic","OPENAI_CHAT_ENABLED":"true"}), patch.object(
            api,"ask_ai",new=AsyncMock(return_value="Обсудим")) as ai, patch.object(
            api.birth_chart,"local_today",return_value=datetime(2026,4,15).date()):
            hello = api.TextRequest(init_data=self.auth,text="Привет")
            self.assertIn("С днём рождения",(await api.chat(hello,Response()))["text"])
            self.assertNotIn("С днём рождения",(await api.chat(hello,Response()))["text"])
            await api.chat(api.TextRequest(init_data=self.auth,text="Сколько мне лет?"),Response())
            prompt = ai.await_args.args[1]
            for part in ("Москва","15.04.1991","10:34",'"возраст": 35'):
                self.assertIn(part,prompt)
            self.assertNotIn(api.SYMBOLIC_MODE,prompt)
        await api.forget_birth(self.payload,Response())
        prefs = (await self.profile())["preferences"]
        self.assertNotIn("birth",prefs)
        self.assertIn("chart",prefs)
        await api.preferences(api.PrefRequest(init_data=self.auth,symbolic=True),Response())
        await api.calculate_chart(request.model_copy(update={"clock":"08:21"}),Response())
        self.assertEqual((await self.profile())["preferences"]["birth"]["clock"],"08:21")
        await api.delete_chart(self.payload,Response())
        self.assertNotIn("birth",(await self.profile())["preferences"])

    async def test_personal_chart_and_deletion(self):
        request = api.ChartRequest(init_data=self.auth,day="1991-04-15",clock="10:34",
                                   lat=51.48,lon=0,zone="Europe/London")
        with self.assertRaises(HTTPException):
            await api.calculate_chart(request,Response())
        await api.preferences(api.PrefRequest(init_data=self.auth,symbolic=True),Response())
        before = await self.profile()
        chart = (await api.calculate_chart(request,Response()))["chart"]
        after = await self.profile()
        self.assertEqual(after["preferences"]["chart"],chart)
        self.assertNotIn(request.day,str(after["preferences"]))
        self.assertEqual(before["chat_remaining"],after["chat_remaining"])
        self.assertEqual(before["remaining_seconds"],after["remaining_seconds"])
        other = await api.profile(api.CalendarRequest(init_data=signed(self.uid+1)),Response())
        self.assertNotIn("chart",other["preferences"])
        with patch.dict(os.environ, {"OPENAI_API_KEY":"synthetic","OPENAI_CHAT_ENABLED":"true"}), patch.object(
            api,"ask_ai",new=AsyncMock(return_value="Обсудим")) as ai:
            await api.chat(api.TextRequest(init_data=self.auth,text="Моя карта"),Response())
            self.assertIn(chart["natal"]["angles"]["ASC"],ai.await_args.args[1])
        await api.delete_chart(api.AuthRequest(init_data=self.auth),Response())
        self.assertNotIn("chart",(await self.profile())["preferences"])

    async def asyncSetUp(self):
        from app.database.engine import engine
        self.addAsyncCleanup(engine.dispose)
        self.uid=10000000000+int(time.time_ns()%10000000000)
        self.auth=signed(self.uid)
        self.env=patch.dict(os.environ, {"BOT_TOKEN":TOKEN})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.payload=api.CalendarRequest(init_data=self.auth,timezone="UTC")
    async def profile(self):
        return await api.profile(self.payload, Response())
    async def test_welcome_once_per_telegram_account(self):
        from app.database.session import AsyncSessionLocal
        from app.users.service import get_user_by_telegram_id
        profile = await self.profile()
        self.assertEqual(profile["call_available_seconds"], 600)
        self.assertEqual(profile["total_seconds"], 600)
        for seconds in (1500, 300, 47, 0):
            async with AsyncSessionLocal() as db:
                user = await get_user_by_telegram_id(db, self.uid)
                user.welcome_seconds = seconds
                await db.commit()
            self.assertEqual((await self.profile())["welcome_seconds"], seconds)

    async def test_real_account_mood_and_admin(self):
        a=await self.profile()
        self.assertEqual(a["welcome_seconds"],600)
        self.assertEqual(a["moods"],[])
        self.assertFalse(a["is_admin"])
        self.assertEqual(a["since"],a["today"])
        with self.assertRaises(HTTPException) as ctx:
            await api.set_mood(api.MoodRequest(init_data=self.auth,day="2000-01-01",mood=4),Response())
        self.assertEqual(ctx.exception.status_code,422)
        await api.set_mood(api.MoodRequest(init_data=self.auth,day=a["today"],mood=2),Response())
        self.assertEqual((await self.profile())["moods"],[{"day":a["today"],"mood":2}])
        with self.assertRaises(HTTPException) as ctx:
            await api.save_style(api.StyleRequest(init_data=self.auth,voice="alloy",style="Спокойный"),Response())
        self.assertEqual(ctx.exception.status_code,403)
        with patch.dict(os.environ,{"OPENAI_API_KEY":"synthetic"}),patch.object(api,"ask_ai",new=AsyncMock(return_value="Наблюдение по отметке.")) as ai:
            result=await api.note(self.payload,Response())
            self.assertEqual(result["note"],"Наблюдение по отметке.")
            self.assertIn('"mood": 2',ai.call_args.args[0])
            self.assertEqual((await api.note(self.payload,Response()))["note"],result["note"])
            self.assertEqual(ai.await_count,1)
    async def test_symbolic_preference_is_free_scoped_and_reversible(self):
        async def change(**values):
            return (await api.preferences(api.PrefRequest(init_data=self.auth, **values),Response()))["preferences"]
        before = await self.profile()
        self.assertFalse(before["preferences"]["symbolic"])
        await change(name="Алина", analysis=False)
        enabled = await change(symbolic=True)
        self.assertEqual(enabled["name"],"Алина")
        self.assertFalse(enabled["analysis"])
        self.assertTrue((await change(activity="Танцы"))["symbolic"])
        after = await self.profile()
        for key in ("remaining_seconds","chat_remaining"):
            self.assertEqual(before[key], after[key])
        self.assertTrue(after["preferences"]["symbolic"])
        with patch.dict(os.environ, {"OPENAI_API_KEY":"synthetic","OPENAI_CHAT_ENABLED":"true"}), patch.object(
            api,"ask_ai",new=AsyncMock(return_value="Обсудим")) as ai:
            for auth, expected in [(self.auth,True),(signed(self.uid+1),False)]:
                await api.chat(api.TextRequest(init_data=auth,text="Расскажи о Human Design"),Response())
                self.assertEqual(api.SYMBOLIC_MODE in ai.await_args.args[1],expected)
        await change(symbolic=False)
        self.assertFalse((await self.profile())["preferences"]["symbolic"])

    async def test_chat_uses_only_current_profile_name(self):
        with patch.dict(os.environ, {"OPENAI_API_KEY":"synthetic","OPENAI_CHAT_ENABLED":"true"}), patch.object(
            api,"ask_ai",new=AsyncMock(return_value="Привет")) as ai:
            for auth,name,other in [(self.auth,"Алина","Лев"),(signed(self.uid+1),"Лев","Алина")]:
                await api.preferences(api.PrefRequest(init_data=auth,name=name,traits="private-trait"),Response())
                await api.chat(api.TextRequest(init_data=auth,text="Привет, я сегодня устал"),Response())
                instructions = ai.await_args.args[1]
                self.assertIn(name,instructions)
                self.assertNotIn(other,instructions)
                self.assertNotIn("private-trait",instructions)

    async def test_chat_voice_shared_background(self):
        from fastapi import BackgroundTasks
        from app.miniapp import continuity, topics
        from app.database.session import AsyncSessionLocal
        from app.users.service import get_user_by_telegram_id
        a = api.AuthRequest(init_data=self.auth)
        b = api.AuthRequest(init_data=signed(self.uid+1))
        result = '{"notes":[{"topic":"фотография","summary":"Осваивает макросъёмку","next_step":"Выбрать объектив"}]}'
        with patch.object(api,"chat_provider",return_value="yandex"), patch.object(
            continuity.ai,"chat_provider",return_value="yandex"), patch.object(
            api,"ask_ai",new=AsyncMock(return_value="Интересно!")) as reply, patch.object(
            continuity.ai,"ask_ai",new=AsyncMock(return_value=result)) as extract:
            tasks = BackgroundTasks()
            await api.chat(api.TextRequest(init_data=a.init_data,text="Я учусь снимать цветы очень крупно",
                history=[{"who":"me","text":"untrusted-history"}]),Response(),tasks)
            await tasks()
            self.assertNotIn("untrusted-history",extract.await_args.args[0])
            rows = (await api.memory_list(a,Response()))["summaries"]
            self.assertIn("макросъёмку",topics.recent_context(topics.background(rows)))
            self.assertEqual((await api.memory_list(b,Response()))["summaries"],[])
            await api.chat(api.TextRequest(init_data=b.init_data,text="Продолжим?"),Response())
            self.assertNotIn("макросъёмку",reply.await_args.args[1])
            async with AsyncSessionLocal() as db:
                user = await get_user_by_telegram_id(db,self.uid)
            voice = continuity.VoiceBuffer(user.id,0)
            voice.add("Мне удалось купить подходящий объектив")
            extract.return_value = result.replace("Осваивает макросъёмку","Купил объектив").replace("Выбрать объектив","")
            await voice.close()
            with patch.object(api,"admin_access",new=AsyncMock(return_value=True)):
                await api.chat(api.TextRequest(init_data=a.init_data,text="Продолжим?"),Response())
            self.assertIn("Купил объектив",reply.await_args.args[1])
            self.assertNotIn("Выбрать объектив",reply.await_args.args[1])
            await api.clear(a,Response())
            await voice.close()
            await continuity.checkpoint(user.id,0,"yandex",["Снова рассказываю про фотоаппарат"],continuity.datetime.utcnow())
            self.assertEqual(extract.await_count,2)

    async def test_revocation_during_summary(self):
        from app.miniapp import continuity
        from fastapi import BackgroundTasks
        tasks = BackgroundTasks()
        async def late_output(*args, **kwargs):
            await api.clear(api.AuthRequest(init_data=self.auth),Response())
            await api.memory_consent(api.MemoryConsentRequest(init_data=self.auth,
                enabled=True,include_topics=True),Response())
            return '{"notes":[{"topic":"учёба","summary":"Готовится к экзамену","next_step":""}]}'
        with patch.object(api,"chat_provider",return_value="yandex"), patch.object(
            continuity.ai,"chat_provider",return_value="yandex"), patch.object(
            api,"ask_ai",new=AsyncMock(return_value="Удачи!")), patch.object(
            continuity.ai,"ask_ai",side_effect=late_output) as extract:
            await api.chat(api.TextRequest(init_data=self.auth,text="Я готовлюсь к экзамену по физике"),Response(),tasks)
            await tasks()
            extract.assert_awaited_once()
            self.assertEqual((await api.memory_list(api.AuthRequest(init_data=self.auth),Response()))["summaries"],[])

    async def test_reply_ledger(self):
        import asyncio
        from fastapi import HTTPException
        from app.admins.service import MAIN_ADMIN_TELEGRAM_ID
        async def send(auth=self.auth):
            return await api.chat(api.TextRequest(init_data=auth,text="Как справиться с волнением?"),Response())
        with patch.object(api,"chat_provider",return_value="yandex"), patch.object(api,"ask_ai",new=AsyncMock(return_value="Ответ")) as ai:
            self.assertEqual((await self.profile())["chat_remaining"],3)
            ai.side_effect=HTTPException(503,"offline")
            with self.assertRaises(HTTPException):
                await send()
            self.assertEqual((await self.profile())["chat_remaining"],3)
            ai.side_effect=None
            for n in (2,1,0):
                await asyncio.sleep(1.02)
                self.assertEqual((await send())["chat_remaining"],n)
            await api.clear(api.AuthRequest(init_data=self.auth),Response())
            with self.assertRaises(HTTPException) as e:
                await send()
            self.assertEqual(e.exception.status_code,402)
            self.assertEqual(ai.await_count,4)
            urgent=await api.chat(api.TextRequest(init_data=self.auth,text="Лучше бы не проснуться"),Response())
            self.assertTrue(urgent["safety"])
            self.assertIn("экстренную",urgent["text"])
            self.assertEqual(ai.await_count,4)
            self.assertEqual((await self.profile())["remaining_seconds"],600)
            for _ in range(4):
                self.assertIsNone((await send(signed(MAIN_ADMIN_TELEGRAM_ID)))["chat_remaining"])

    async def test_yandex_chat_and_followup(self):
        env={"YANDEX_CLOUD_API_KEY":"synthetic","YANDEX_CLOUD_FOLDER_ID":"folder",
             "OPENAI_CHAT_ENABLED":"false","OPENAI_API_KEY":""}
        with patch.dict(os.environ, env), patch.object(api,"ask_ai",new=AsyncMock(return_value="Что произошло?")) as ai:
            await api.preferences(api.PrefRequest(init_data=self.auth,name="Анна"),Response())
            self.assertTrue((await self.profile())["chat_available"])
            hello=await api.chat(api.TextRequest(init_data=self.auth,text="Привет, Криш!"),Response())
            self.assertEqual(hello,{"text":"Привет, Анна!"})
            ai.assert_not_awaited()
            turns=[{"who":"me","text":"Привет, Криш!"},{"who":"owl","text":hello["text"]}]
            await api.chat(api.TextRequest(init_data=self.auth,text="У меня тяжёлый день",history=turns),Response())
            self.assertEqual(ai.await_args.kwargs["provider"],"yandex")
            self.assertIn(api.INSTRUCTIONS,ai.await_args.args[1])
            self.assertEqual(ai.await_args.kwargs["history"],[
                {"role":"user","content":"Привет, Криш!"},{"role":"assistant","content":"Привет, Анна!"}])
            self.assertNotIn("У меня тяжёлый день",str((await self.profile())["preferences"]))

    async def test_memory_defaults_without_overwriting_user_choice(self):
        from app.database.session import AsyncSessionLocal
        from app.users.service import get_user_by_telegram_id
        from app.miniapp.models import MemoryConsent
        from app.miniapp.memory import topic_action, remember_from_voice
        from app.miniapp import topics
        a = api.AuthRequest(init_data=self.auth)
        state = await api.memory_list(a, Response())
        async with AsyncSessionLocal() as db:
            uid = (await get_user_by_telegram_id(db, self.uid)).id
            self.assertIsNone(await db.get(MemoryConsent, uid))
        self.assertTrue(await remember_from_voice(uid, state["revision"], "name", "Иван"))
        args = {"topic":"учёба", "summary":"Выбрал предмет", "next_step":""}
        self.assertTrue((await topic_action(uid, state["revision"], "call", topics.SAVE, args))["saved"])
        self.assertEqual(len((await api.memory_list(a, Response()))["summaries"]), 1)
        await api.memory_consent(api.MemoryConsentRequest(init_data=self.auth, enabled=False), Response())
        self.assertFalse((await self.profile())["memory_enabled"])
        self.assertFalse(await remember_from_voice(uid, state["revision"], "name", "Иван"))
        self.assertFalse((await topic_action(uid, state["revision"], "call", topics.SAVE, args))["saved"])
        self.assertFalse((await api.memory_list(a, Response()))["enabled"])

    async def test_memory_isolation_consent_and_revocation(self):
        from app.database.session import AsyncSessionLocal
        from app.users.service import get_user_by_telegram_id
        from app.miniapp.memory import remember_from_voice
        a = api.AuthRequest(init_data=self.auth)
        b = api.AuthRequest(init_data=signed(self.uid+1))
        profile = await self.profile()
        self.assertTrue(profile["memory_enabled"])
        self.assertTrue(profile["memory_topics"])
        self.assertTrue((await api.memory_list(a, Response()))["topics"])
        state = await api.memory_consent(api.MemoryConsentRequest(init_data=self.auth, enabled=True), Response())
        revision = state["revision"]
        async with AsyncSessionLocal() as db:
            user_id = (await get_user_by_telegram_id(db, self.uid)).id
        self.assertTrue(await remember_from_voice(user_id, revision, "name", "Иван"))
        self.assertTrue(await remember_from_voice(user_id, revision, "name", "Ваня"))
        self.assertTrue(await remember_from_voice(user_id, revision, "interest", "Фотография"))
        state = await api.memory_list(a, Response())
        self.assertEqual({f["fact"] for f in state["facts"]}, {"Ваня", "Фотография"})
        fact_id = state["facts"][0]["id"]
        await api.memory_consent(api.MemoryConsentRequest(init_data=b.init_data, enabled=True), Response())
        self.assertEqual((await api.memory_list(b, Response()))["facts"], [])
        with self.assertRaises(HTTPException):
            await api.memory_delete(api.MemoryDeleteRequest(init_data=b.init_data, id=fact_id), Response())
        await api.memory_delete(api.MemoryDeleteRequest(init_data=self.auth, id=fact_id), Response())
        self.assertFalse(await remember_from_voice(user_id, revision, "interest", "Старый сеанс"))
        state = await api.memory_consent(api.MemoryConsentRequest(init_data=self.auth, enabled=False), Response())
        self.assertFalse(state["enabled"])
        self.assertEqual(state["facts"], [])
        self.assertFalse(await remember_from_voice(user_id, state["revision"], "name", "Иван"))
        await api.memory_consent(api.MemoryConsentRequest(init_data=self.auth, enabled=True), Response())
        self.assertEqual((await api.memory_list(a, Response()))["facts"], [])
        await api.clear(a, Response())
        self.assertFalse((await api.memory_list(a, Response()))["enabled"])

    async def test_voice_accounting_and_no_regrant(self):
        from app.database.session import AsyncSessionLocal
        from app.users.service import get_user_by_telegram_id
        a=await self.profile()
        async with AsyncSessionLocal() as db:
            user=await get_user_by_telegram_id(db,self.uid)
            user_id=user.id
            user.welcome_seconds=12
            await db.commit()
        call=await claim(user_id)
        with self.assertRaises(HTTPException) as ctx:
            await claim(user_id)
        self.assertEqual(ctx.exception.status_code,409)
        x=await reserve(user_id,call)
        self.assertEqual(x[:2],(10,0))
        self.assertEqual((await reserve(user_id,call))[:2],(2,0))
        self.assertEqual((await reserve(user_id,call))[:2],(0,0))
        await finish(user_id,call)
        a=await self.profile()
        self.assertEqual(a["remaining_seconds"],0)
        self.assertEqual(a["spoken_seconds"],12)
        with self.assertRaises(HTTPException) as ctx:
            await claim(user_id)
        self.assertEqual(ctx.exception.status_code,402)
        await api.clear(api.AuthRequest(init_data=self.auth),Response())
        self.assertEqual((await self.profile())["remaining_seconds"],0)
    async def test_signed_payment_idempotence(self):
        import httpx
        from admin_api import app
        await self.profile()
        expiry=(datetime.now(timezone.utc)+timedelta(days=30)).isoformat()
        event={"name":"new_subscription","payload":{"subscription_id":12,"period_id":34,
            "telegram_user_id":self.uid,"amount":500000,"currency":"rub","expires_at":expiry}}
        body=json.dumps(event).encode()
        sig=hmac.new(b"ci-tribute",body,hashlib.sha256).hexdigest()
        with patch.dict(os.environ,{"TRIBUTE_API_KEY":"ci-tribute","TRIBUTE_SUBSCRIPTION_ID":"12","TRIBUTE_PERIOD_ID":"34","TRIBUTE_CHECKOUT_ENABLED":"true"}):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://test") as client:
                self.assertEqual((await client.post("/tribute/webhook",content=body)).status_code,403)
                r=await client.post("/tribute/webhook",content=body,headers={"trbt-signature":sig})
                self.assertEqual(r.json()["status"],"ok")
                self.assertEqual((await client.post("/tribute/webhook",content=body,headers={"trbt-signature":sig})).json()["status"],"already_processed")
            with patch.object(api,"checkout_urls",new=AsyncMock(return_value={})):
                a=await self.profile()
            self.assertTrue(a["has_subscription"])
            self.assertEqual(a["paid_seconds"],216000)
            self.assertEqual(a["welcome_seconds"],600)
            self.assertTrue(a["checkout_url"].endswith("s12Ac"))

@unittest.skipUnless(os.getenv("RUN_DB_TESTS")=="1", "Requires isolated migrated PostgreSQL")
class TopicDatabaseTests(unittest.IsolatedAsyncioTestCase):
    async def test_topics_are_scoped_and_revocable(self):
        from app.database.engine import engine
        from app.database.session import AsyncSessionLocal
        from app.users.service import get_user_by_telegram_id
        from app.miniapp.memory import topic_action
        from app.miniapp import topics
        self.addAsyncCleanup(engine.dispose)
        uid = 30000000000 + time.time_ns() % 1000000000
        data = {"topic": "экзамен", "summary": "Выбрал предмет", "next_step": ""}
        with patch.dict(os.environ, {"BOT_TOKEN": TOKEN}):
            async def enable(account, allow):
                state = await api.memory_consent(api.MemoryConsentRequest(
                    init_data=signed(account), enabled=True, include_topics=allow), Response())
                async with AsyncSessionLocal() as db:
                    return (await get_user_by_telegram_id(db, account)).id, state["revision"]
            a = await enable(uid, False)
            self.assertFalse((await topic_action(*a, "call", topics.SAVE, data))["saved"])
            a, b = await enable(uid, True), await enable(uid+1, True)
            for summary in ["Выбрал предмет", "Сдал экзамен"]:
                self.assertTrue((await topic_action(*a, "call", topics.SAVE, dict(data, summary=summary)))["saved"])
            matches = await topic_action(*a, "next", topics.FIND, {"query":"экзамен"})
            self.assertEqual([x["summary"] for x in matches["matches"]], ["Сдал экзамен"])
            self.assertEqual((await topic_action(*b, "next", topics.FIND, {"query":"экзамен"}))["matches"], [])
            await api.clear(api.AuthRequest(init_data=signed(uid)), Response())
            await enable(uid, True)
            self.assertFalse((await topic_action(*a, "call", topics.SAVE, data))["saved"])
            self.assertEqual((await api.memory_list(api.AuthRequest(init_data=signed(uid)), Response()))["summaries"], [])
