"""Private admin API entry point; no payment webhook is exposed here."""
import os

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

import app.database.models
from app.database.session import AsyncSessionLocal
from app.api.miniapp_admin import router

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
