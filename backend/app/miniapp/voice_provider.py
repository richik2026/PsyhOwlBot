"""Server-only Realtime provider selection for all callers."""
import hashlib
import os
from dataclasses import dataclass

from app.miniapp.voice_profile import realtime_model, session_settings
from app.miniapp.voice_audio import YANDEX_PCM_RATE

YANDEX_MODEL = "speech-realtime-deepseek-v4-flash"

@dataclass(frozen=True)
class VoiceConnection:
    provider: str
    url: str
    model: str
    headers: dict
    session: dict

def selected_provider(*, owner):
    # Preserve the already configured Timeweb variable; it now applies globally.
    return "yandex" if os.getenv("VOICE_OWNER_PROVIDER", "").strip().lower() == "yandex" else "openai"

def voice_available(*, owner):
    if selected_provider(owner=owner) == "yandex":
        return all(os.getenv(k, "").strip() for k in (
            "YANDEX_CLOUD_API_KEY", "YANDEX_CLOUD_FOLDER_ID", "YANDEX_VOICE_AGENT_ID"))
    return bool(os.getenv("OPENAI_API_KEY"))

def connection(*, owner, uid, instructions, style):
    provider = selected_provider(owner=owner)
    if not voice_available(owner=owner):
        raise ValueError("Missing voice configuration")
    if provider == "yandex":
        folder = os.environ["YANDEX_CLOUD_FOLDER_ID"].strip()
        model = os.getenv("YANDEX_REALTIME_MODEL", "").strip() or YANDEX_MODEL
        # The saved agent supplies its own prompt, voice and turn settings.
        # Explicit PCM transport matches the documented saved-agent integration.
        # Voice, prompt, and VAD still come from the agent.
        return VoiceConnection(provider,
            "wss://ai.api.cloud.yandex.net/v1/realtime/openai",
            f"gpt://{folder}/{model}",
            {"Authorization": "Api-Key " + os.environ["YANDEX_CLOUD_API_KEY"].strip(),
             "x-data-logging-enabled": "false"},
            {"type": "realtime", "prompt": {"id": os.environ["YANDEX_VOICE_AGENT_ID"].strip(), "variables": {}},
             "audio": {direction: {"format": {"type": "audio/pcm", "rate": YANDEX_PCM_RATE}}
                       for direction in ("input", "output")}})
    model = realtime_model()
    return VoiceConnection(provider, "wss://api.openai.com/v1/realtime", model,
        {"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"],
         "OpenAI-Safety-Identifier": hashlib.sha256(f"krish:{uid}".encode()).hexdigest()},
        session_settings(instructions, style, model=model))

def owner_error(provider, category, openai_errors):
    if provider == "openai":
        return openai_errors.get(category, openai_errors["provider"])
    return {
        "quota": "Yandex AI Studio: проверь баланс и лимиты.",
        "authentication": "Yandex AI Studio: проверь API-ключ в Timeweb.",
        "model_access": "Yandex AI Studio: проверь доступ сервисного аккаунта, каталог, модель и ID агента.",
        "rate_limit": "Yandex AI Studio: превышен лимит запросов.",
        "provider": "Не удалось запустить голос Яндекса. Проверь модель, ID агента и логи Timeweb.",
    }.get(category, "Не удалось запустить голос Яндекса.")
