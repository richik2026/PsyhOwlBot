from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.miniapp_admin import router as miniapp_admin_router
import app.database.models  # Register all SQLAlchemy mappings

from app.api.tribute import router as tribute_router

app = FastAPI(title="Sovenok Krish")

app.include_router(tribute_router)
app.include_router(miniapp_admin_router)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://richik2026.github.io"],
    allow_credentials=False,
    allow_methods=["POST"],
    allow_headers=["Content-Type"],
    max_age=600,
)


@app.get("/health")
def health():
    return {"status": "ok", "service": "Sovenok Krish"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
