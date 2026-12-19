"""Small, testable configuration for Krish's native speech-to-speech sessions."""
import os

DEFAULT_MODEL = "gpt-realtime-2.1-mini"
VOICES = frozenset({"alloy", "coral", "ash", "sage", "cedar", "marin"})
STYLE_PROMPTS = {
    "Заботливый": "Тёплый, внимательный и деликатный тон. Отражай чувства без шаблонных утешений.",
    "Спокойный": "Ровный, мягкий темп. Давай человеку время собраться с мыслями.",
    "Дружелюбный": "Лёгкая непринуждённая беседа. Уместный юмор, если настроение человека это позволяет.",
    "Живой": "Естественная выразительная интонация, гибкий ритм и лёгкий юмор; не переигрывай.",
}
DEFAULT_STYLE = {"voice": "cedar", "style": "Заботливый"}

VOICE_INSTRUCTIONS = (
    "Говори естественным разговорным русским языком, с мягкой, живой интонацией. "
    "Произноси слова чётко, без дикторского тона и нарочитого театрального шёпота. "
    "Подстраивай темп и эмоциональную выразительность к ситуации: мягче при тяжёлых чувствах, "
    "с лёгкой улыбкой или коротким естественным смешком только в подходящий момент. "
    "Никогда не смейся над болью человека. Не изображай человеческое тело или реальные личные переживания. "
    "Обычно отвечай двумя-тремя короткими разговорными фразами, не читай лекции. "
    "Если уместно, задай один открытый вопрос; не превращай каждую реплику в опрос. "
    "Не повторяй постоянно одинаковые вводные слова, имя пользователя и фразы поддержки. "
    "Если человек заканчивает мысль, внимательно выслушай его; не торопи. "
    "Не произноси вслух сценические ремарки, списки инструкций и технические термины."
)

def realtime_model():
    return os.getenv("OPENAI_REALTIME_MODEL") or DEFAULT_MODEL

def session_settings(base_instructions, style):
    voice = style.get("voice")
    selected = style.get("style")
    if voice not in VOICES:
        voice = DEFAULT_STYLE["voice"]
    tone = STYLE_PROMPTS.get(selected, STYLE_PROMPTS[DEFAULT_STYLE["style"]])
    return {
        "type": "realtime",
        "instructions": base_instructions + "\n" + VOICE_INSTRUCTIONS + "\n" + tone,
        "output_modalities": ["audio"],
        "audio": {
            "input": {
                "format": {"type": "audio/pcm", "rate": 24000},
                "turn_detection": {"type": "semantic_vad", "eagerness": "low",
                                   "create_response": True, "interrupt_response": True},
            },
            "output": {"format": {"type": "audio/pcm", "rate": 24000}, "voice": voice},
        },
    }

# Never relay provider error text, keys, or the user's conversation to logs/client.
class VoiceProviderError(RuntimeError):
    def __init__(self, category):
        super().__init__(category)
        self.category = category

def provider_category(error=None, status=None):
    if not isinstance(error, dict):
        error = {}
    code = error.get("code")
    if not isinstance(code, str):
        code = ""
    if code in {"insufficient_quota", "billing_hard_limit_reached", "billing_not_active"}:
        return "quota"
    if status == 401 or code in {"invalid_api_key", "invalid_authentication"}:
        return "authentication"
    if status in {403, 404} or code in {"model_not_found", "permission_denied", "unsupported_model"}:
        return "model_access"
    if status == 429 or code in {"rate_limit_exceeded", "rate_limit_error"}:
        return "rate_limit"
    return "provider"

OWNER_ERRORS = {
    "quota": "OpenAI API: проверь баланс и лимиты расходов.",
    "authentication": "OpenAI API: проверь ключ в Timeweb.",
    "model_access": "OpenAI API: проверь доступ проекта к выбранной Realtime-модели.",
    "rate_limit": "OpenAI API: достигнут лимит запросов. Попробуй позже и проверь Limits.",
    "provider": "Не удалось запустить голос OpenAI. Проверь модель и логи приложения в Timeweb.",
}
