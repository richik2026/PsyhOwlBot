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

from app.api.miniapp_user import get_style
from app.admins.service import MAIN_ADMIN_TELEGRAM_ID
from app.miniapp.voice_profile import VoiceProviderError, provider_category, OWNER_ERRORS
from app.miniapp.voice_provider import connection, selected_provider, voice_available, owner_error
from app.miniapp.voice_audio import forward_budgeted_audio, PCMRateBridge
from app.database.session import AsyncSessionLocal
from app.miniapp.access import authenticate, registered_user
from app.miniapp.ai import INSTRUCTIONS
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
        for name in ("YANDEX_CLOUD_API_KEY", "OPENAI_API_KEY", "BOT_TOKEN", "DATABASE_URL", "YANDEX_CLOUD_FOLDER_ID", "YANDEX_VOICE_AGENT_ID"):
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
        owner = uid == MAIN_ADMIN_TELEGRAM_ID
        provider = selected_provider(owner=owner)
        if not voice_available(owner=owner):
            raise HTTPException(503, "Голосовое общение пока недоступно")
        if auth.get("consent") is not True:
            raise HTTPException(403, "Требуется согласие на обработку голоса")
        if provider == "yandex" and auth.get("consent_provider") != "yandex":
            raise HTTPException(403, "Обнови Mini App и подтверди обработку голоса в Yandex AI Studio")
        if provider == "openai" and auth.get("consent_provider") not in (None, "openai"):
            raise HTTPException(403, "Обнови Mini App и подтверди обработку голоса в OpenAI")
        async with AsyncSessionLocal() as db:
            user = await registered_user(db, uid, info)
            user_id = user.id
            style = await get_style(db)
            await db.commit()
        stage = "claim"
        call_id = await claim(user_id)
        config = connection(owner=owner, uid=uid, instructions=INSTRUCTIONS, style=style)
        stage = "provider_connect"
        log.info("Voice connecting: %s", provider)
        async with aiohttp.ClientSession(timeout=aiohttp.ClientTimeout(total=None, connect=12, sock_connect=12)) as client:
            async with client.ws_connect(config.url,
                params={"model":config.model}, headers=config.headers, heartbeat=20, max_msg_size=2_000_000) as upstream:
                stage = "session_update"
                await upstream.send_json({"type":"session.update","session":config.session})
                async def wait_initialized():
                    while True:
                        msg = await upstream.receive()
                        if msg.type != aiohttp.WSMsgType.TEXT:
                            raise RuntimeError("Voice provider disconnected")
                        evt = json.loads(msg.data)
                        if evt.get("type") == "session.updated":
                            if provider == "yandex":
                                try:
                                    return PCMRateBridge.from_yandex_session(evt.get("session") or {})
                                except ValueError as exc:
                                    log.warning("Yandex Realtime session returned unsupported audio format: %s", exc)
                                    raise VoiceProviderError("provider") from None
                            return PCMRateBridge(24000, 24000)
                        if evt.get("type") == "error":
                            error = evt.get("error")
                            if provider == "yandex":
                                log.warning("YANDEX SESSION UPDATE ERROR: %s", startup_error_summary(error))
                            raise VoiceProviderError(provider_category(error))
                bridge = await asyncio.wait_for(wait_initialized(), timeout=15)
                stage = "audio"
                log.info("Voice session initialized: %s input=%s output=%s", provider, bridge.input_rate, bridge.output_rate)

                async def meter():
                    nonlocal free, paid, generation, block_start, reason, started
                    elapsed = 0
                    started = time.monotonic()
                    while True:
                        # If a DB request stalls, no audio is forwarded until reservation succeeds.
                        ready.clear()
                        free = paid = 0
                        free, paid, generation, remaining = await asyncio.wait_for(reserve(user_id, call_id), timeout=12)
                        count = free+paid
                        if count <= 0:
                            reason = generation if generation in ("daily_limit","period_limit","exhausted") else "exhausted"
                            return
                        block_start = time.monotonic()
                        await control({"type":"ready" if elapsed == 0 else "balance",
                                       "seconds":elapsed, "remaining_seconds":remaining+count,
                                       "block_seconds":count})
                        ready.set()
                        await asyncio.sleep(max(0, block_start+count-time.monotonic()))
                        elapsed += count
                        free = paid = 0
                        if elapsed >= 3500:
                            reason = "session_limit"
                            return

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
                        if len(audio) > 16000 or len(audio)%2 or byte_count > (time.monotonic()-started+3)*50000:
                            reason = "error"
                            return
                        await forward_budgeted_audio(ready, upstream.send_json, {
                            "type":"input_audio_buffer.append","audio":base64.b64encode(bridge.upstream(audio)).decode()
                        })

                async def receive():
                    nonlocal reason
                    playing = False
                    async for msg in upstream:
                        if msg.type != aiohttp.WSMsgType.TEXT: break
                        evt = json.loads(msg.data)
                        kind = evt.get("type")
                        if kind == "error":
                            raise VoiceProviderError(provider_category(evt.get("error")))
                        if kind == "response.done":
                            response = evt.get("response") or {}
                            if response.get("status") == "failed":
                                details = response.get("status_details") or {}
                                raise VoiceProviderError(provider_category(details.get("error")))
                        if kind == "response.created":
                            playing = True
                        if kind == "response.output_audio.delta" and (provider != "yandex" or playing):
                            await forward_budgeted_audio(ready, socket.send_bytes,
                                bridge.downstream(base64.b64decode(evt["delta"], validate=True)), send_lock)
                        elif kind == "input_audio_buffer.speech_started":
                            playing = False
                            bridge.down_state = None
                            await forward_budgeted_audio(ready, socket.send_json,
                                {"type":"interrupt"}, send_lock)
                        elif kind == "response.output_audio.done" and (provider != "yandex" or playing):
                            await forward_budgeted_audio(ready, socket.send_json,
                                {"type":"listening"}, send_lock)
                    reason = "error"
                tasks = [asyncio.create_task(fn()) for fn in (meter, transmit, receive)]
                try:
                    done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
                    for task in done:
                        task.result()
                finally:
                    ready.clear()
                    for task in tasks: task.cancel()
                    await asyncio.gather(*tasks, return_exceptions=True)
    except HTTPException as exc:
        reason = "exhausted" if exc.status_code == 402 else ("daily_limit" if exc.status_code==429 and "Дневной" in str(exc.detail) else "period_limit" if exc.status_code==429 else "unavailable")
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
                unused = max(0, free+paid-math.ceil(max(0,time.monotonic()-block_start))) if block_start else 0
                paid_refund = min(paid, unused)
                await finish(user_id, call_id, unused-paid_refund, paid_refund, generation)
            except Exception:
                log.warning("Voice session finalization failed")
        try:
            await control({"type":"ended","reason":reason})
            await socket.close()
        except Exception:
            pass
