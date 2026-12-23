"""Authenticated PCM audio bridge. The browser never receives provider keys."""
import asyncio
import base64
import json
import logging
import math
import os
import re
import time
import aiohttp
from fastapi import APIRouter, WebSocket, HTTPException, WebSocketDisconnect

from app.miniapp import birth_chart
from app.api.miniapp_user import get_style, get_voice_provider, addressing
from app.admins.service import MAIN_ADMIN_TELEGRAM_ID
from app.miniapp.voice_profile import VoiceProviderError, provider_category, OWNER_ERRORS
from app.miniapp.voice_provider import connection, voice_available, owner_error
from app.miniapp.voice_audio import forward_budgeted_audio, PCMRateBridge, client_pcm_rate, valid_pcm_chunk
from app.database.session import AsyncSessionLocal
from app.miniapp.access import authenticate, registered_user
from app.miniapp.ai import INSTRUCTIONS, SYMBOLIC_MODE, chart_context
from app.miniapp.memory import snapshot, remember_from_voice, summaries, topic_action
from app.miniapp import topics, safety, continuity
from app.miniapp.memory_rules import memory_context, memory_tool, parse_tool_call, tool_output
from app.miniapp.voice_ledger import claim, reserve, finish

router = APIRouter(prefix="/miniapp/user", tags=["miniapp-voice"])
log = logging.getLogger(__name__)
ORIGIN = "https://richik2026.github.io"


def startup_error_summary(error):
    """Only called before microphone audio is forwarded; redact credentials."""
    if not isinstance(error, dict):
        return "unstructured error"
    parts = []
    for field in ("type", "code", "param", "message"):
        value = error.get(field)
        if not isinstance(value, (str, int)):
            continue
        value = str(value)
        for name in ("YANDEX_CLOUD_API_KEY", "DASHSCOPE_API_KEY", "QWEN_REALTIME_URL", "OPENAI_API_KEY", "BOT_TOKEN", "DATABASE_URL", "YANDEX_CLOUD_FOLDER_ID", "YANDEX_VOICE_AGENT_ID"):
            secret = os.getenv(name, "").strip()
            if secret:
                value = value.replace(secret, "[redacted]")
        value = re.sub(r"[A-Za-z0-9_+/=.-]{24,}", "[redacted]", value)
        value = " ".join(value.split())[:300]
        parts.append(f"{field}={value}")
    return "; ".join(parts) or "no error fields"

@router.websocket("/voice")
async def voice(socket: WebSocket):
    if socket.headers.get("origin") != ORIGIN:
        await socket.close(code=1008)
        return
    await socket.accept()
    uid = call_id = user_id = None
    buffer = None
    free = paid = 0
    generation = None
    block_start = 0.0
    reason = "ended"
    provider = "openai"
    stage = "authentication"
    ready = asyncio.Event()
    started = time.monotonic()
    send_lock = asyncio.Lock()

    async def control(data):
        async with send_lock:
            await socket.send_json(data)

    try:
        auth = await asyncio.wait_for(socket.receive_json(), timeout=8)
        if not isinstance(auth, dict) or not isinstance(auth.get("init_data"), str) or len(auth["init_data"]) > 16384:
            raise HTTPException(401, "Открой Mini App заново в Telegram")
        uid, info = authenticate(auth["init_data"])
        try:
            capture_rate = client_pcm_rate(auth.get("capture_rate"))
        except ValueError:
            raise HTTPException(400, "Неподдерживаемый формат микрофона. Обнови Mini App.") from None
        owner = uid == MAIN_ADMIN_TELEGRAM_ID
        if auth.get("consent") is not True:
            raise HTTPException(403, "Требуется согласие на обработку голоса")
        async with AsyncSessionLocal() as db:
            provider = await get_voice_provider(db)
            if not voice_available(provider=provider):
                raise HTTPException(503, "Голосовое общение пока недоступно")
            if provider == "qwen" and auth.get("consent_version") != 2:
                raise HTTPException(403, "Обнови Mini App через /start и подтверди обработку голоса")
            consent = auth.get("consent_provider")
            if consent != provider and not (provider == "openai" and consent is None):
                raise HTTPException(403, "Изменились настройки разговора. Начни разговор заново и подтверди обработку голоса.")
            user = await registered_user(db, uid, info)
            user_id = user.id
            style = await get_style(db)
            address, symbolic, chart, birth = await addressing(db, user)
            memory = await snapshot(db, user_id)
            topic_context = topics.recent_context(topics.background(await summaries(db, user_id))) if memory.get("topics") else ""
            await db.commit()
        stage = "claim"
        call_id = await claim(user_id)
        if provider == "yandex" and memory.get("topics"):
            buffer = continuity.VoiceBuffer(user_id, memory["revision"])
        safety_mode = False
        elapsed = 0
        remaining = 0

        async def run_segment():
            nonlocal safety_mode, stage, free, paid, generation, block_start, reason, started, elapsed, remaining
            config = connection(owner=owner, uid=uid, instructions=INSTRUCTIONS, style=style, provider=provider)
            session_config = config.session.copy()
            # Saved agents receive the same behavioral rules as chat without
            # changing their voice, turn detection or prompt ID.
            context = (INSTRUCTIONS + "\n" if provider == "yandex" else "") + address
            if birth and memory["enabled"] and not safety_mode:
                today = birth_chart.local_today(auth.get("timezone"))
                context += birth_chart.personal_context(birth, today, elapsed == 0)
            if symbolic and not safety_mode:
                context += SYMBOLIC_MODE + chart_context(chart)
            if safety_mode:
                context += "\n" + safety.FOCUS
            elif memory["enabled"]:
                context += "\n" + memory_context(memory["facts"])
                session_config["tools"] = [memory_tool()]
                if memory.get("topics"):
                    context += topic_context
                    session_config["tools"].extend(topics.tools())
            if provider != "yandex":
                session_config["instructions"] = session_config["instructions"] + "\n" + context
            stage = "provider_connect"
            async with client.ws_connect(config.url,
                params={"model":config.model}, headers=config.headers, heartbeat=20, max_msg_size=2_000_000) as upstream:
                stage = "session_update"
                async def wait_created():
                    while True:
                        msg = await upstream.receive()
                        if msg.type != aiohttp.WSMsgType.TEXT:
                            raise RuntimeError("Voice provider disconnected")
                        evt = json.loads(msg.data)
                        if evt.get("type") == "session.created":
                            return
                        if evt.get("type") == "error":
                            raise VoiceProviderError(provider_category(evt.get("error")))
                if provider == "qwen":
                    await asyncio.wait_for(wait_created(), timeout=10)
                await upstream.send_json({"type":"session.update","session":session_config})
                async def wait_initialized():
                    while True:
                        msg = await upstream.receive()
                        if msg.type != aiohttp.WSMsgType.TEXT:
                            raise RuntimeError("Voice provider disconnected")
                        evt = json.loads(msg.data)
                        if evt.get("type") == "session.updated":
                            if provider == "yandex":
                                try:
                                    return PCMRateBridge.from_yandex_session(evt.get("session") or {}, capture_rate)
                                except ValueError as exc:
                                    log.warning("Yandex Realtime session returned unsupported audio format: %s", exc)
                                    raise VoiceProviderError("provider") from None
                            return PCMRateBridge(16000 if provider == "qwen" else 24000, 24000, capture_rate)
                        if evt.get("type") == "error":
                            error = evt.get("error")
                            raise VoiceProviderError(provider_category(error))
                bridge = await asyncio.wait_for(wait_initialized(), timeout=15)
                if provider == "yandex":
                    # Preserve the saved agent's instructions and voice; add per-user context
                    # in a system conversation item, not by replacing prompt.id.
                    import uuid
                    context_id = "memory_" + uuid.uuid4().hex
                    await upstream.send_json({"type": "conversation.item.create", "item": {
                        "id": context_id, "type": "message", "role": "system",
                        "content": [{"type": "input_text", "text": context}]}})
                    async def wait_context():
                        while True:
                            msg = await upstream.receive()
                            if msg.type != aiohttp.WSMsgType.TEXT:
                                raise RuntimeError("Memory context disconnected")
                            evt = json.loads(msg.data)
                            if evt.get("type") == "error":
                                raise VoiceProviderError(provider_category(evt.get("error")))
                            if evt.get("type") in ("conversation.item.created", "conversation.item.added") and (evt.get("item") or {}).get("id") == context_id:
                                return
                    await asyncio.wait_for(wait_context(), timeout=8)
                stage = "audio"
                log.info("Voice session initialized: %s capture=%s input=%s output=%s", provider, capture_rate, bridge.input_rate, bridge.output_rate)

                async def meter():
                    nonlocal free, paid, generation, block_start, reason, started
                    nonlocal elapsed, remaining
                    started = time.monotonic()
                    while True:
                        # If a DB request stalls, no audio is forwarded until reservation succeeds.
                        ready.clear()
                        # Resume the unused part of a reservation after a provider rollover.
                        if not (free or paid):
                            free, paid, generation, remaining = await asyncio.wait_for(reserve(user_id, call_id), timeout=12)
                        count = free+paid
                        if count <= 0:
                            reason = generation if generation in ("period_limit","exhausted") else "exhausted"
                            return
                        block_start = time.monotonic()
                        await control({"type":"ready" if elapsed == 0 else "balance",
                                       "seconds":elapsed, "remaining_seconds":remaining+count,
                                       "block_seconds":count, "capture_rate":capture_rate})
                        ready.set()
                        await asyncio.sleep(max(0, block_start+count-time.monotonic()))
                        elapsed += count
                        free = paid = 0

                async def transmit():
                    nonlocal reason
                    byte_count = 0
                    while True:
                        msg = await socket.receive()
                        if msg["type"] == "websocket.disconnect": return
                        if msg.get("text") == "end": return
                        audio = msg.get("bytes")
                        if not audio: continue
                        byte_count += len(audio)
                        if not valid_pcm_chunk(len(audio), byte_count, time.monotonic()-started, capture_rate):
                            reason = "error"
                            return
                        await forward_budgeted_audio(ready, upstream.send_json, {
                            "type":"input_audio_buffer.append","audio":base64.b64encode(bridge.upstream(audio)).decode()
                        })

                voice_call_id = call_id

                async def receive():
                    nonlocal reason, safety_mode
                    playing = False
                    response_id = None
                    qwen_responding = False
                    qwen_cancel_pending = False
                    pending_tools = {}
                    seen_calls = set()
                    followups = 0
                    async for msg in upstream:
                        if msg.type != aiohttp.WSMsgType.TEXT: break
                        evt = json.loads(msg.data)
                        kind = evt.get("type")
                        if buffer and kind == "conversation.item.input_audio_transcription.completed":
                            buffer.add(evt.get("transcript"))
                        if not safety_mode and safety.voice_signal(evt):
                            safety_mode = True
                            await forward_budgeted_audio(ready, socket.send_json,
                                {"type": "safety"}, send_lock)
                            await forward_budgeted_audio(ready, upstream.send_json, safety.reminder())
                            continue
                        if kind == "error":
                            error = evt.get("error") or {}
                            # Cancel can race the provider finishing a turn.
                            if provider == "qwen" and qwen_cancel_pending and isinstance(error, dict):
                                message = str(error.get("message", "")).lower()
                                if error.get("code") in ("response_cancel_not_active", "no_active_response") or ("no active response" in message and "cancel" in message):
                                    qwen_cancel_pending = False
                                    continue
                            raise VoiceProviderError(provider_category(error))
                        if memory["enabled"] and playing and kind in ("response.output_item.done", "response.function_call_arguments.done") and (not evt.get("response_id") or evt.get("response_id") == response_id):
                            item = evt.get("item") if kind == "response.output_item.done" else evt
                            if isinstance(item, dict) and (kind != "response.output_item.done" or item.get("type") == "function_call"):
                                call = parse_tool_call(item)
                                if call and call[0] not in seen_calls and len(pending_tools) < 8:
                                    if topic_context and item.get("name") in (topics.SAVE, topics.FIND):
                                        pending_tools[call[0]] = topics.parse(item)
                                    else:
                                        pending_tools[call[0]] = call[1]
                        if kind == "response.done":
                            if response_id and (evt.get("response") or {}).get("id") not in (None, response_id):
                                continue
                            qwen_responding = False
                            qwen_cancel_pending = False
                            response = evt.get("response") or {}
                            if response.get("status") == "failed":
                                details = response.get("status_details") or {}
                                raise VoiceProviderError(provider_category(details.get("error")))
                            if memory["enabled"] and playing and response.get("status", "completed") == "completed":
                                for item in response.get("output") or []:
                                    if not isinstance(item, dict) or item.get("type") != "function_call":
                                        continue
                                    call = parse_tool_call(item)
                                    if call and call[0] not in seen_calls and len(pending_tools) < 8:
                                        pending_tools[call[0]] = topics.parse(item) if memory.get("topics") and item.get("name") in (topics.SAVE, topics.FIND) else call[1]
                            if memory["enabled"] and pending_tools:
                                calls, pending_tools = pending_tools, {}
                                if playing and response.get("status", "completed") == "completed":
                                    if followups >= 3:
                                        continue
                                    followups += 1
                                    for call_id, fact in calls.items():
                                        seen_calls.add(call_id)
                                        result = {"saved": False}
                                        if fact and not safety_mode and (fact[0] == topics.FIND or not buffer or not buffer.disabled):
                                            try:
                                                if fact[0] in (topics.SAVE, topics.FIND):
                                                    result = await asyncio.wait_for(topic_action(
                                                        user_id, memory["revision"], voice_call_id, *fact), timeout=4)
                                                else:
                                                    result["saved"] = await asyncio.wait_for(remember_from_voice(
                                                        user_id, memory["revision"], *fact), timeout=4)
                                            except Exception:
                                                # No argument values or raw database errors in logs.
                                                log.warning("Voice memory write failed")
                                        await forward_budgeted_audio(ready, upstream.send_json, tool_output(call_id, result))
                                    await forward_budgeted_audio(ready, upstream.send_json, {"type": "response.create"})
                        if kind == "response.created":
                            playing = True
                            response_id = (evt.get("response") or {}).get("id")
                            qwen_responding = provider == "qwen"
                        if provider == "qwen":
                            # DashScope sends the original Realtime event names.
                            if kind == "response.audio.delta":
                                kind = "response.output_audio.delta"
                            elif kind == "response.audio.done":
                                kind = "response.output_audio.done"
                        current_audio = (provider == "openai" or playing) and (
                            provider != "qwen" or not response_id or evt.get("response_id") == response_id)
                        if kind == "response.output_audio.delta" and current_audio:
                            await forward_budgeted_audio(ready, socket.send_bytes,
                                bridge.downstream(base64.b64decode(evt["delta"], validate=True)), send_lock)
                        elif kind == "input_audio_buffer.speech_started":
                            playing = False
                            pending_tools.clear()
                            followups = 0
                            if provider == "qwen" and qwen_responding:
                                qwen_responding = False
                                qwen_cancel_pending = True
                                await upstream.send_json({"type": "response.cancel"})
                            bridge.down_state = None
                            await forward_budgeted_audio(ready, socket.send_json,
                                {"type":"interrupt"}, send_lock)
                        elif kind == "response.output_audio.done" and current_audio:
                            await forward_budgeted_audio(ready, socket.send_json,
                                {"type":"listening"}, send_lock)
                    return "provider_closed"
                tasks = [asyncio.create_task(fn()) for fn in (meter, transmit, receive)]
                try:
                    done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                    for task in done:
                        task.result()
                    return done == {tasks[2]} and tasks[2].result() == "provider_closed"
                finally:
                    ready.clear()
                    for task in tasks: task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)

        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, connect=12, sock_connect=12)) as client:
            while True:
                try:
                    closed = await run_segment()
                except aiohttp.ClientConnectionError:
                    if stage != "audio":
                        raise
                    closed = True
                if not closed:
                    break
                # Only renew established sessions. Avoid a tight retry loop on outages.
                if provider != "yandex" or time.monotonic() - started < 30:
                    reason = "error"
                    break
                used = min(free + paid, math.ceil(time.monotonic() - block_start))
                elapsed += used
                paid -= max(0, used - free)
                free = max(0, free - used)
                block_start = 0
                await control({"type":"renewing"})
                async with AsyncSessionLocal() as db:
                    address, symbolic, chart, birth = await addressing(db, user)
                    memory = await snapshot(db, user_id)
                    topic_context = topics.recent_context(topics.background(await summaries(db, user_id))) if memory.get("topics") else ""
    except HTTPException as exc:
        reason = "exhausted" if exc.status_code == 402 else ("period_limit" if exc.status_code==429 else "unavailable")
        try: await control({"type":"error","message":exc.detail,"reason":reason})
        except Exception: pass
    except (VoiceProviderError, aiohttp.WSServerHandshakeError) as exc:
        category = exc.category if isinstance(exc, VoiceProviderError) else provider_category(status=exc.status)
        log.warning("Voice provider unavailable (%s stage=%s): %s", provider, stage, category)
        reason = "error"
        message = owner_error(provider, category, OWNER_ERRORS) if uid == MAIN_ADMIN_TELEGRAM_ID else "Голосовое общение временно недоступно. Попробуй чуть позже."
        try: await control({"type":"error","message":message,"reason":reason})
        except Exception: pass
    except (WebSocketDisconnect, asyncio.CancelledError):
        reason = "ended"
    except Exception as exc:
        log.warning("Voice session failed (%s stage=%s): %s", provider, stage, type(exc).__name__)
        reason = "error"
        message = (f"Не удалось подключиться: {provider}, этап {stage} ({type(exc).__name__})."
                   if uid == MAIN_ADMIN_TELEGRAM_ID else "Не удалось подключиться к Совёнку. Попробуй ещё раз.")
        try: await control({"type":"error","message":message,"reason":reason})
        except Exception: pass
    finally:
        if call_id:
            try:
                # Any abnormal process death can consume at most the last 10-second reservation.
                unused = max(0, free+paid-math.ceil(max(0,time.monotonic()-block_start))) if block_start else free+paid
                paid_refund = min(paid, unused)
                await finish(user_id, call_id, unused-paid_refund, paid_refund, generation)
            except Exception:
                log.warning("Voice session finalization failed")
        try:
            await control({"type":"ended","reason":reason})
            await socket.close()
        except Exception:
            pass
        if buffer:
            await buffer.close()
