"""Production Mini App API."""
import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

import app.database.models
from app.database.session import AsyncSessionLocal
from app.api.miniapp_admin import router
from app.api.miniapp_user import router as user_router
from app.api.miniapp_voice import router as voice_router
from app.api.tribute import router as tribute_router
from app.miniapp.voice_provider import selected_provider, voice_available

app = FastAPI(title="Sovenok Admin API", docs_url=None, redoc_url=None, openapi_url=None)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://richik2026.github.io"],
    allow_credentials=False,
    allow_methods=["POST"],
    allow_headers=["Content-Type"],
    max_age=600,
)
app.include_router(router)
app.include_router(user_router)
app.include_router(voice_router)
app.include_router(tribute_router)


@app.get("/health")
async def health():
    if not os.getenv("BOT_TOKEN"):
        raise HTTPException(503, "Not configured")
    try:
        async with AsyncSessionLocal() as session:
            await session.execute(text("SELECT 1"))
    except Exception:
        raise HTTPException(503, "Database unavailable") from None
    return {"status": "ok"}



@app.get("/miniapp/version")
def miniapp_version():
    return {"version": "1.1-yandex-bridge", "voice_provider": selected_provider(owner=False),
            "voice_available": voice_available(owner=False)}
