"""Simulate twelve hours and a Yandex socket rollover without recording audio."""
import asyncio
import json
import os
from contextlib import AsyncExitStack
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

os.environ.setdefault("DATABASE_URL","postgresql+asyncpg://test:test@localhost/test")
from app.api import miniapp_voice as api
from app.miniapp.destiny import matrix


def test_twelve_hours_one_call():
    asyncio.run(simulate())


def test_safety_event_survives_rollover():
    asyncio.run(simulate(crisis=True))


async def simulate(crisis=False):
    now = 100
    left = 43200
    segments = 0
    boundary = asyncio.Event()
    real_sleep = asyncio.sleep

    async def sleep(seconds):
        nonlocal now
        if now == 3700 and not boundary.is_set():
            boundary.set()
            await asyncio.Future()
        now += seconds
        await real_sleep(0)

    async def reserve(uid, call):
        nonlocal left
        count = min(left, 10)
        left -= count
        return 0, count, None, left

    async def events():
        nonlocal segments
        segments += 1
        if segments == 1:
            if crisis:
                for _ in range(2):
                    yield SimpleNamespace(type=api.aiohttp.WSMsgType.TEXT,data=json.dumps({
                        "type":"conversation.item.input_audio_transcription.completed",
                        "transcript":"Лучше бы не проснуться"}))
            await boundary.wait()
        else:
            await asyncio.Future()
        if False:
            yield

    async def wait():
        await asyncio.Future()

    socket=AsyncMock(headers={"origin":api.ORIGIN})
    socket.receive_json.return_value=dict(init_data="fake",consent=True,consent_provider="yandex")
    socket.receive.side_effect=wait
    client=MagicMock()
    upstream=client.ws_connect.return_value.__aenter__.return_value
    async def ack():
        sent=upstream.send_json.await_args.args[0]
        if sent["type"]=="session.update":
            assert ("tools" in sent["session"]) == (not crisis)
            event={"type":"session.updated"}
        else:
            assert api.INSTRUCTIONS in sent["item"]["content"][0]["text"]
            assert ("06:35" in sent["item"]["content"][0]["text"]) == (not crisis)
            assert (api.SYMBOLIC_MODE in sent["item"]["content"][0]["text"]) == (not (crisis and segments))
            assert ("Матрица судьбы, 22 аркана. Центр" in sent["item"]["content"][0]["text"]) == (not (crisis and segments))
            if crisis and segments:
                assert api.safety.FOCUS in sent["item"]["content"][0]["text"]
            assert "Алина" in sent["item"]["content"][0]["text"]
            event={"type":"conversation.item.created","item":{"id":sent["item"]["id"]}}
        return SimpleNamespace(type=api.aiohttp.WSMsgType.TEXT,data=json.dumps(event))
    upstream.receive.side_effect=ack
    upstream.__aiter__.side_effect=events
    finish=AsyncMock()
    claim=AsyncMock(return_value="test")
    async with AsyncExitStack() as stack:
        stack.enter_context(patch.multiple(api,
            time=SimpleNamespace(monotonic=lambda:now),
            asyncio=SimpleNamespace(**{**vars(asyncio),"sleep":sleep}),
            AsyncSessionLocal=MagicMock(),authenticate=lambda data:(1,{}),
            get_voice_provider=AsyncMock(return_value="yandex"),voice_available=lambda **kw:True,
            addressing=AsyncMock(return_value=("Алина", True, {"matrix":matrix("1999-01-02")}, {"day":"1999-01-02","clock":"06:35"})),registered_user=AsyncMock(return_value=SimpleNamespace(id=1)),get_style=AsyncMock(),
            snapshot=AsyncMock(return_value={"enabled":not crisis, "facts":[]}),claim=claim,finish=finish,reserve=reserve,
            connection=lambda **kw:SimpleNamespace(session={},url="",model="",headers={})))
        stack.enter_context(patch.object(api.aiohttp,"ClientSession",return_value=MagicMock(__aenter__=AsyncMock(return_value=client))))
        await asyncio.wait_for(api.voice(socket),10)
    messages=[m.args[0] for m in socket.send_json.await_args_list]
    if crisis:
        assert messages.count({"type":"safety"}) == 1
        assert "не проснуться" not in str(messages)
    assert messages[-1]=={"type":"ended","reason":"exhausted"},messages[-2:]
    assert segments==2 and left==0 and now==43300
    assert messages[-2]["seconds"]==43190
    claim.assert_awaited_once()
    finish.assert_awaited_once()
