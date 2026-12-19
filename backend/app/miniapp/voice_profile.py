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

# Language and accent are separate controls. Apply the same profile to every
# selectable voice; the provider's preset remains responsible for its timbre.
RUSSIAN_LANGUAGE = (
    "# Язык / Language\n"
    "Язык всех реплик Криша — русский (ru-RU). Формулируй мысли сразу по-русски, "
    "обычными словами носителя языка, не буквальным переводом с английского. "
    "Междометия, отдельные иностранные слова и акцент собеседника не меняют язык ответа. "
    "Произноси имя Криш и название Совёнок по правилам русской фонетики."
)

RUSSIAN_ACCENT = (
    "# Произношение / Accent\n"
    "Native Russian pronunciation (ru-RU): standard contemporary spoken Russian as spoken by "
    "a native speaker from Russia, without foreign-accented phonetics. "
    "Сохраняй естественный русский выговор на протяжении всей реплики. "
    "Ставь нормативное словесное ударение, естественно редуцируй безударные гласные, "
    "различай твёрдые и мягкие согласные, произноси русские р, ы, щ и ш естественно. "
    "Используй естественную русскую мелодику вопроса и утверждения, без английской интонации, "
    "искусственного послогового чтения и преувеличенного акцента. "
    "Не копируй иностранный акцент собеседника. "
    "Эти требования касаются только произношения; сохраняй тембр выбранного голоса."
)

VOICE_INSTRUCTIONS = (
    "Говори естественным разговорным русским языком, с мягкой, живой интонацией. "
    "Произноси слова чётко, без дикторского тона и нарочитого театрального шёпота. "
    "Подстраивай темп и эмоциональную выразительность к ситуации: мягче при тяжёлых чувствах, "
    "с лёгкой улыбкой или коротким естественным смешком только в подходящий момент. "
    "Никогда не смейся над болью человека. Не изображай человеческое тело или реальные личные переживания. "
    "Говори как в непринуждённой устной беседе: разная длина фраз, естественный ритм, обычные слова. Не читай лекции и не используй канцелярит. "
    "Иногда достаточно просто отреагировать на услышанное, без вопроса и совета. Если уместно, задай один конкретный вопрос; не превращай беседу в интервью. "
    "Не повторяй одинаковые вводные, обращение по имени и заученные фразы поддержки. Не начинай каждый ответ с «Я понимаю», «Мне жаль» или «Это нормально». "
    "Если человек заканчивает мысль, внимательно выслушай его; не торопи. "
    "Не произноси вслух сценические ремарки, списки инструкций и технические термины."
)

def realtime_model():
    return os.getenv("OPENAI_REALTIME_MODEL") or DEFAULT_MODEL

def session_settings(base_instructions, style, *, model=None):
    voice = style.get("voice")
    selected = style.get("style")
    if voice not in VOICES:
        voice = DEFAULT_STYLE["voice"]
    tone = STYLE_PROMPTS.get(selected, STYLE_PROMPTS[DEFAULT_STYLE["style"]])
    session = {
        "type": "realtime",
        "instructions": "\n\n".join((
            base_instructions, RUSSIAN_LANGUAGE, RUSSIAN_ACCENT,
            "# Характер и манера речи\n" + VOICE_INSTRUCTIONS + "\n" + tone,
        )),
        "output_modalities": ["audio"],
        "audio": {
            "input": {
                "format": {"type": "audio/pcm", "rate": 24000},
                "noise_reduction": {"type": "near_field"},
                "turn_detection": {"type": "server_vad", "threshold": 0.62,
                                   "prefix_padding_ms": 300, "silence_duration_ms": 850,
                                   "create_response": True, "interrupt_response": True},
            },
            "output": {"format": {"type": "audio/pcm", "rate": 24000}, "voice": voice},
        },
    }
    # Reasoning-capable models accept this knob. Legacy models do not.
    if (model or realtime_model()).startswith("gpt-realtime-2"):
        session["reasoning"] = {"effort": "low"}
    return session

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
