"""Server-only Realtime provider selection for all callers."""
import hashlib
import os
from dataclasses import dataclass
from urllib.parse import urlsplit

from app.miniapp.voice_profile import realtime_model, session_settings
from app.miniapp.voice_audio import YANDEX_PCM_RATE

YANDEX_MODEL = "speech-realtime-deepseek-v4-flash"
QWEN_MODEL = "qwen3.8-omni-flash-realtime"
SELECTABLE_PROVIDERS = ("yandex", "qwen")
PROVIDER_SETTING = "miniapp.voice_provider"

def qwen_url():
    value = os.getenv("QWEN_REALTIME_URL", "").strip()
    try:
        url = urlsplit(value)
        if (url.scheme == "wss" and url.hostname and
                url.hostname.endswith((".ap-southeast-1.maas.aliyuncs.com", ".cn-beijing.maas.aliyuncs.com")) and
                url.port in (None, 443) and not url.username and not url.password and
                url.path == "/api-ws/v1/realtime" and not url.query and not url.fragment):
            return value
    except ValueError:
        pass
    return ""

def qwen_voice():
    return os.getenv("QWEN_REALTIME_VOICE", "").strip() or "Tina"


@dataclass(frozen=True)
class VoiceConnection:
    provider: str
    url: str
    model: str
    headers: dict
    session: dict

def selected_provider(*, owner=False, configured=None):
    if configured in SELECTABLE_PROVIDERS:
        return configured
    # Preserve the deployed Timeweb selection until an administrator changes it.
    default = os.getenv("VOICE_OWNER_PROVIDER", "").strip().lower()
    return default if default in SELECTABLE_PROVIDERS else "openai"

def voice_available(*, owner=False, provider=None):
    provider = provider or selected_provider(owner=owner)
    if provider == "qwen":
        return bool(os.getenv("DASHSCOPE_API_KEY", "").strip() and qwen_url())
    if provider == "yandex":
        return all(os.getenv(k, "").strip() for k in (
            "YANDEX_CLOUD_API_KEY", "YANDEX_CLOUD_FOLDER_ID", "YANDEX_VOICE_AGENT_ID"))
    return provider == "openai" and bool(os.getenv("OPENAI_API_KEY"))

def provider_options():
    return [
        {"id": "yandex", "name": "Yandex AI Studio", "model": os.getenv("YANDEX_REALTIME_MODEL", "").strip() or YANDEX_MODEL, "available": voice_available(provider="yandex")},
        {"id": "qwen", "name": "Qwen", "model": QWEN_MODEL, "available": voice_available(provider="qwen"), "voice": qwen_voice()},
    ]

def connection(*, owner, uid, instructions, style, provider=None):
    provider = provider or selected_provider(owner=owner)
    if not voice_available(owner=owner, provider=provider):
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
             "audio": {
                 "input": {"format": {"type": "audio/pcm", "rate": YANDEX_PCM_RATE},
                           "languages": ["ru-RU"]},
                 "output": {"format": {"type": "audio/pcm", "rate": YANDEX_PCM_RATE}}}})
    if provider == "qwen":
        # Reuse Krish's behavioral instructions, not OpenAI's wire schema.
        prompt = session_settings(instructions, style)["instructions"]
        prompt += ("\n\nТы Совёнок; изредка уместно упомянуть перья или совиные привычки, "
                   "но не превращай каждую реплику в шутку. Не растягивай буквы вроде «Ааааа» "
                   "и не озвучивай ремарки. В повседневной беседе отвечай кратко и естественно.")
        return VoiceConnection(provider, qwen_url(), QWEN_MODEL,
            {"Authorization": "Bearer " + os.environ["DASHSCOPE_API_KEY"].strip()},
            {"modalities": ["text", "audio"], "instructions": prompt,
             "audio": {
                 "input": {"format": {"type": "pcm", "sample_rate": 16000, "sample_format": "s16le",
                                      "channels": 1, "packing": "interleaved", "channel_layout": "mono"}},
                 "output": {"voice": qwen_voice(), "format": {"type": "pcm", "sample_rate": 24000}},
             },
             "turn_detection": {"type": "semantic_vad", "threshold": 0.5, "silence_duration_ms": 1200},
             "input_audio_transcription": None, "enable_search": False})
    model = realtime_model()
    return VoiceConnection(provider, "wss://api.openai.com/v1/realtime", model,
        {"Authorization": "Bearer " + os.environ["OPENAI_API_KEY"],
         "OpenAI-Safety-Identifier": hashlib.sha256(f"krish:{uid}".encode()).hexdigest()},
        session_settings(instructions, style, model=model))

def owner_error(provider, category, openai_errors):
    if provider == "openai":
        return openai_errors.get(category, openai_errors["provider"])
    if provider == "qwen":
        return {
            "quota": "Alibaba Cloud: проверь баланс и квоту Qwen.",
            "authentication": "Alibaba Cloud: проверь DASHSCOPE_API_KEY и регион рабочего пространства.",
            "model_access": "Alibaba Cloud: проверь доступ к Qwen3.8 Omni Flash Realtime и Workspace URL.",
            "rate_limit": "Alibaba Cloud: превышен лимит запросов.",
            "provider": "Не удалось запустить Qwen. Проверь Workspace URL, модель, голос и логи Timeweb.",
        }.get(category, "Не удалось запустить Qwen.")
    return {
        "quota": "Yandex AI Studio: проверь баланс и лимиты.",
        "authentication": "Yandex AI Studio: проверь API-ключ в Timeweb.",
        "model_access": "Yandex AI Studio: проверь доступ сервисного аккаунта, каталог, модель и ID агента.",
        "rate_limit": "Yandex AI Studio: превышен лимит запросов.",
        "provider": "Не удалось запустить голос Яндекса. Проверь модель, ID агента и логи Timeweb.",
    }.get(category, "Не удалось запустить голос Яндекса.")
